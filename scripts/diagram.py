"""Render a diagram in the Underdoc style as HTML/CSS, then a PNG with headless Chrome.

The style constants live in the design system (docs/assets/underdoc.css), not in
the spec: the spec carries the content and the layout, the stylesheet carries the
look. Standard library only; the PNG step shells out to Chrome when it is
installed.
"""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSS = ROOT / "docs" / "assets" / "underdoc.css"

#: the two canvas presets, in CSS pixels
CANVAS_PRESETS = {"architecture": (1400, 900), "cover": (1080, 1350)}

#: Chrome is the renderer; these are the usual names it goes by
CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)

#: average glyph width as a fraction of the font size, per family
WIDTH_FACTOR = {"serif": 0.50, "sans": 0.55, "mono": 0.60}


def number(value: float) -> str:
    """Format a number for CSS: 244 instead of 244.0, 13.5 stays 13.5."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def text_width(text: str, size: float, family: str = "sans", bold: bool = False) -> float:
    """Estimate a rendered text width; the browser measures real text, this is for layout."""
    factor = WIDTH_FACTOR[family] + (0.04 if bold else 0)
    return len(text) * size * factor


def canvas_size(value: str | list[int] | tuple[int, int] | None) -> tuple[int, int]:
    """Resolve a canvas preset name, a WxH string, or a [width, height] pair."""
    if value is None:
        return CANVAS_PRESETS["architecture"]
    if isinstance(value, str):
        key = value.strip().lower()
        if key in CANVAS_PRESETS:
            return CANVAS_PRESETS[key]
        match = re.fullmatch(r"(\d+)\s*[x×]\s*(\d+)", key)
        if not match:
            raise ValueError(f"unknown canvas: {value!r}")
        return int(match.group(1)), int(match.group(2))
    return int(value[0]), int(value[1])


# --- Stations --------------------------------------------------------------


def station_box(station: dict) -> tuple[float, float, float, float]:
    """Return (x, y, width, height), computing a size when the spec omits one."""
    x, y = station["at"]
    if "size" in station:
        return x, y, station["size"][0], station["size"][1]
    pad = station.get("pad", 20)
    widths = []
    for line in station.get("label", []):
        widths.append(text_width(line, station.get("label_size", 16)))
    for line in station.get("detail", []):
        widths.append(text_width(line, station.get("detail_size", 13.5)))
    for line in station.get("mono", []):
        widths.append(text_width(line, 11, "mono"))
    for line in station.get("lines", []):
        widths.append(text_width(line, 12.5))
    if station.get("system"):
        widths.append(text_width(station["system"], station.get("system_size", 24), "serif"))
    if station.get("step"):
        widths = [w + 24 for w in widths]  # room for the step circle
    chips = station.get("chips", [])
    if chips:
        widths.append(sum(text_width(c, 10.5) + 48 for c in chips) + 10 * (len(chips) - 1) + 22)
    if station.get("store"):
        widths.append(132 + 2 * pad)
    width = max(widths + [120]) + pad
    height = 24
    if station.get("system"):
        height = 16 + 0.75 * station.get("system_size", 24) + 28
    if station.get("step") or station.get("label"):
        height += 6 + 20 * max(0, len(station.get("label", [])) - 1) + 26
    height += 19 * len(station.get("detail", [])) + 18 * len(station.get("mono", []))
    height += 18 * len(station.get("lines", []))
    if station.get("panel"):
        height += 56
    badges = station.get("badges", [])
    if badges:
        height += 12 + 22 * ((len(badges) + 3) // 4)
    if station.get("note"):
        height += 18
    if station.get("store"):
        height += 53
    return x, y, width, height + 12


def station_html(station: dict) -> str:
    x, y, width, height = station_box(station)
    dark = station.get("tone") == "dark"
    classes = "station dark" if dark else "station light"
    style = [
        f"left:{number(x)}px",
        f"top:{number(y)}px",
        f"width:{number(width)}px",
        f"height:{number(height)}px",
        f"--rx:{number(station.get('rx', 10))}px",
        f"--stroke:{number(station.get('stroke_width', 2))}px",
    ]
    for key, variable in (("system_size", "--system"), ("label_size", "--label"), ("detail_size", "--detail")):
        if station.get(key) is not None:
            style.append(f"{variable}:{number(station[key])}px")
    out = [f'<div class="{classes}" data-station="{escape(station["id"])}" style="{";".join(style)}">']

    chips = station.get("chips", [])
    if chips:
        out.append('<div class="chips">' + "".join(f'<span class="chip">{escape(chip)}</span>' for chip in chips) + "</div>")
    if station.get("system"):
        out.append(f'<div class="system">{escape(station["system"])}</div>')
    if station.get("step") is not None or station.get("label"):
        out.append('<div class="step">')
        if station.get("step") is not None:
            out.append(f'<span class="numeral">{escape(str(station["step"]))}</span>')
        if station.get("label"):
            out.append('<div class="label">' + "".join(f"<div>{escape(line)}</div>" for line in station["label"]) + "</div>")
        out.append("</div>")
    if station.get("detail"):
        out.append('<div class="detail">' + "".join(f"<div>{escape(line)}</div>" for line in station["detail"]) + "</div>")
    if station.get("mono"):
        out.append('<div class="mono">' + "".join(f"<div>{escape(line)}</div>" for line in station["mono"]) + "</div>")
    if station.get("lines"):
        out.append('<div class="lines">' + "".join(f"<div>{escape(line)}</div>" for line in station["lines"]) + "</div>")
    if station.get("panel"):
        panel = station["panel"]
        subtitle = f'<div class="panel-sub">{escape(panel["subtitle"])}</div>' if panel.get("subtitle") else ""
        out.append(f'<div class="panel"><div class="panel-title">{escape(panel["title"])}</div>{subtitle}</div>')
    badges = station.get("badges", [])
    if badges:
        out.append('<div class="badges">' + "".join(f'<span class="badge">{escape(badge)}</span>' for badge in badges) + "</div>")
    if station.get("note"):
        out.append(f'<div class="st-note">{escape(station["note"])}</div>')
    if station.get("store"):
        store = station["store"]
        detail = f'<span class="store-detail">{escape(store["detail"])}</span>' if store.get("detail") else ""
        out.append(
            '<div class="store"><div class="store-top">'
            f'<span class="store-label">{escape(store["label"])}</span>'
            f'</div><div class="store-body">{detail}</div></div>'
        )
    out.append("</div>")
    return "\n".join(out)


# --- Arrows ----------------------------------------------------------------


def station_index(stations: dict[str, dict]) -> dict[str, tuple[float, float, float, float]]:
    return {key: station_box(value) for key, value in stations.items()}


def overlap_mid(start_a: float, size_a: float, start_b: float, size_b: float) -> float:
    return max(start_a, start_b) + (min(start_a + size_a, start_b + size_b) - max(start_a, start_b)) / 2


def arrow_geometry(arrow: dict, boxes: dict[str, tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    """Return the (x1, y1, x2, y2) of an arrow: explicit points, an override, or the facing sides."""
    if "points" in arrow:
        (x1, y1), (x2, y2) = arrow["points"]
        return x1, y1, x2, y2
    fx, fy, fw, fh = boxes[arrow["from"]]
    tx, ty, tw, th = boxes[arrow["to"]]
    gap = 8
    if arrow.get("y") is not None:
        y = arrow["y"]
        if fx + fw <= tx:
            return fx + fw, y, tx - gap, y
        if tx + tw <= fx:
            return fx, y, tx + tw + gap, y
        return fx + fw, y, tx, y
    if arrow.get("x") is not None:
        x = arrow["x"]
        if fy + fh <= ty:
            return x, fy + fh, x, ty - gap
        if ty + th <= fy:
            return x, fy, x, ty + th + gap
        return x, fy + fh, x, ty
    if fx + fw <= tx:
        y = overlap_mid(fy, fh, ty, th)
        return fx + fw, y, tx - gap, y
    if tx + tw <= fx:
        y = overlap_mid(fy, fh, ty, th)
        return fx, y, tx + tw + gap, y
    if fy + fh <= ty:
        x = overlap_mid(fx, fw, tx, tw)
        return x, fy + fh, x, ty - gap
    return fx + fw / 2, fy + fh / 2, tx + tw / 2, ty + th / 2


def arrow_label(arrow: dict, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, str]:
    """Return (x, baseline, size, anchor) for an arrow's label."""
    vertical = abs(y2 - y1) > abs(x2 - x1)
    size = arrow.get("label_size", 12 if vertical else 11)
    if vertical:
        x = arrow.get("label_x", x1 + 10)
        baseline = arrow.get("label_y", (y1 + y2) / 2 + size * 0.35)
        anchor = arrow.get("label_anchor", "start")
    else:
        x = arrow.get("label_x", (x1 + x2) / 2)
        baseline = arrow.get("label_y", y1 - 12)
        anchor = arrow.get("label_anchor", "middle")
    if arrow.get("label_x") is not None:
        x = arrow["label_x"]
    if arrow.get("label_y") is not None:
        baseline = arrow["label_y"]
    if arrow.get("label_anchor") is not None:
        anchor = arrow["label_anchor"]
    return x, baseline, size, anchor


def arrow_html(arrow: dict, boxes: dict[str, tuple[float, float, float, float]]) -> str:
    x1, y1, x2, y2 = arrow_geometry(arrow, boxes)
    length = math.hypot(x2 - x1, y2 - y1)
    angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
    line = (
        f'<div class="arrow" style="left:{number(x1)}px;top:{number(y1)}px;'
        f'width:{number(length)}px;transform:rotate({number(angle)}deg)"></div>'
    )
    if not arrow.get("label"):
        return line
    x, baseline, size, anchor = arrow_label(arrow, x1, y1, x2, y2)
    shift = {"middle": "translateX(-50%)", "end": "translateX(-100%)"}.get(anchor, "none")
    label = (
        f'<span class="arrow-label" style="left:{number(x)}px;top:{number(baseline - size * 0.8)}px;'
        f'font-size:{number(size)}px;transform:{shift}">{escape(arrow["label"])}</span>'
    )
    return line + "\n" + label


# --- Free elements ---------------------------------------------------------


def planned_html(planned: dict) -> str:
    x, y = planned.get("at", [64, 660])
    width, height = planned.get("size", [430, 150])
    lines = "".join(f'<div class="planned-line">{escape(line)}</div>' for line in planned.get("lines", []))
    note = f'<div class="planned-note">{escape(planned["note"])}</div>' if planned.get("note") else ""
    return (
        f'<div class="planned" style="left:{number(x)}px;top:{number(y)}px;width:{number(width)}px;height:{number(height)}px">'
        f'<div class="planned-title">{escape(planned.get("title", "Planned"))}</div>{lines}{note}</div>'
    )


def legend_html(legend: dict) -> str:
    x, y = legend.get("at", [530, 680])
    items = []
    for item in legend.get("items", []):
        kind = item.get("kind", "swatch")
        if kind == "store":
            mark = '<span class="legend-store"></span>'
        elif kind == "dashed":
            mark = '<span class="legend-swatch dashed"></span>'
        else:
            mark = '<span class="legend-swatch dark"></span>' if item.get("tone") == "dark" else '<span class="legend-swatch"></span>'
        items.append(f'<span class="legend-item">{mark}{escape(item["label"])}</span>')
    return f'<div class="legend" style="left:{number(x)}px;top:{number(y)}px">' + "".join(items) + "</div>"


def pullquote_html(note: dict) -> str:
    x, y = note.get("at", [530, 744])
    quote = "".join(f"<div>{escape(line)}</div>" for line in note.get("quote", []))
    line = ""
    if note.get("line"):
        top = note.get("line_y", y + 50) - y
        line = f'<div class="pullquote-line" style="top:{number(top)}px">{escape(note["line"])}</div>'
    return f'<blockquote class="pullquote" style="left:{number(x)}px;top:{number(y)}px">{quote}{line}</blockquote>'


def wordmark_html(wordmark: dict) -> str:
    x, y = wordmark.get("at", [1156, 730])
    width, height = wordmark.get("size", [180, 64])
    return (
        f'<div class="wordmark" style="left:{number(x)}px;top:{number(y)}px;'
        f'width:{number(width)}px;height:{number(height)}px">{escape(wordmark.get("text", "the underdoc."))}</div>'
    )


# --- Document --------------------------------------------------------------


def build(spec: dict, css: str) -> str:
    """Render a spec to a standalone HTML page with the design system inlined."""
    width, height = canvas_size(spec.get("canvas"))
    preset = "cover" if (width, height) == CANVAS_PRESETS["cover"] else "architecture"
    margin = 90 if preset == "cover" else spec.get("margin", 64)

    stations: dict[str, dict] = {}
    body: list[str] = []
    header = [f'<header class="header" style="left:{margin}px;right:{margin}px">']
    header.append(f'<h1 class="title">{escape(spec["title"])}</h1>')
    if spec.get("subtitle"):
        header.append(f'<p class="subtitle">{escape(spec["subtitle"])}</p>')
    header.append('<div class="rule"></div></header>')
    body.append("\n".join(header))

    for section in spec.get("sections", []):
        for station in section.get("stations", []):
            stations[station["id"]] = station
            body.append(station_html(station))

    boxes = station_index(stations)
    for arrow in spec.get("arrows", []):
        body.append(arrow_html(arrow, boxes))

    if spec.get("planned"):
        body.append(planned_html(spec["planned"]))
    if spec.get("legend"):
        body.append(legend_html(spec["legend"]))
    if spec.get("note"):
        body.append(pullquote_html(spec["note"]))
    if spec.get("wordmark"):
        body.append(wordmark_html(spec["wordmark"]))

    return "\n".join(
        [
            "<!doctype html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            f"<title>{escape(spec['title'])}</title>",
            "<style>",
            css.rstrip(),
            "</style>",
            "</head>",
            "<body>",
            f'<div class="canvas {preset}" style="width:{width}px;height:{height}px">',
            *body,
            "</div>",
            "</body>",
            "</html>",
            "",
        ]
    )


def find_chrome() -> str | None:
    """Return the Chrome binary: the macOS app bundle or a command on PATH."""
    for candidate in CHROME_CANDIDATES:
        if candidate.startswith("/"):
            if Path(candidate).exists():
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def render_png(html_path: Path, png_path: Path, width: int, height: int) -> bool:
    """Screenshot the HTML at the exact canvas size (2x); return False when Chrome is unavailable."""
    chrome = find_chrome()
    if chrome is None:
        print(f"Chrome not found: wrote {html_path} only, no PNG rendered")
        return False
    png_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        chrome,
        "--headless",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--screenshot={png_path.resolve()}",
        f"--window-size={width},{height}",
        "--force-device-scale-factor=2",
        html_path.resolve().as_uri(),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode == 0 and png_path.exists():
        return True
    # older or newer Chrome may refuse the mode or the flag; retry with the new headless mode
    command[1] = "--headless=new"
    retry = subprocess.run(command, check=False, capture_output=True, text=True)
    if retry.returncode == 0 and png_path.exists():
        print("rendered with --headless=new (--headless was refused)")
        return True
    print(f"Chrome failed to render {html_path}: {retry.stderr.strip() or retry.stdout.strip()}", file=sys.stderr)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="JSON spec of the diagram")
    parser.add_argument("--html", type=Path, help="where to write the HTML")
    parser.add_argument("--png", type=Path, help="where to write the PNG (needs Chrome)")
    parser.add_argument("--canvas", help="canvas preset or size: architecture, cover, or 1400x900")
    parser.add_argument("--css", type=Path, default=DEFAULT_CSS, help="the design system stylesheet")
    args = parser.parse_args(argv)

    spec = json.loads(args.spec.read_text())
    if args.canvas:
        spec["canvas"] = args.canvas
    width, height = canvas_size(spec.get("canvas"))
    html_text = build(spec, args.css.read_text())
    html_path = args.html or args.spec.with_suffix(".html")
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html_text)
    print(f"wrote {html_path} ({width}x{height})")

    if args.png:
        render_png(html_path, args.png, width, height)
    return 0


if __name__ == "__main__":
    sys.exit(main())
