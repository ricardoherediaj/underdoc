"""Render a diagram in the Underdoc monochrome style from a JSON spec.

The style constants live here, not in the spec: the spec carries the content
and the layout, this renderer carries the look. Standard library only; the PNG
step shells out to macOS qlmanage when it is available.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

# --- Style constants -------------------------------------------------------

SERIF = "Georgia, 'Times New Roman', serif"
SANS = "'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "'SF Mono', Menlo, monospace"

BLACK = "#000000"
WHITE = "#ffffff"
MUTED = "#555555"
BODY = "#444444"
FAINT = "#cfcfcf"

TITLE_SIZE = 44
SUBTITLE_SIZE = 17

#: average glyph width as a fraction of the font size, per family
WIDTH_FACTOR = {"serif": 0.50, "sans": 0.55, "mono": 0.60}


def number(value: float) -> str:
    """Format a number for SVG: 244 instead of 244.0, 13.5 stays 13.5."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def text_width(text: str, size: float, family: str = "sans", bold: bool = False) -> float:
    """Estimate a rendered text width; stdlib has no font metrics."""
    factor = WIDTH_FACTOR[family] + (0.04 if bold else 0)
    return len(text) * size * factor


class Svg:
    """A tiny SVG document builder."""

    def __init__(self, width: int, height: int, title: str, description: str) -> None:
        self.width = width
        self.height = height
        self.lines: list[str] = []
        self.title = title
        self.description = description

    def add(self, markup: str) -> None:
        self.lines.append("  " + markup)

    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: float,
        fill: str = BLACK,
        font: str = SANS,
        bold: bool = False,
        italic: bool = False,
        anchor: str | None = None,
    ) -> None:
        attrs = [
            f'x="{number(x)}"',
            f'y="{number(y)}"',
            f'font-family="{font}"',
            f'font-size="{number(size)}"',
            f'fill="{fill}"',
        ]
        if bold:
            attrs.append('font-weight="bold"')
        if italic:
            attrs.append('font-style="italic"')
        if anchor:
            attrs.append(f'text-anchor="{anchor}"')
        self.add(f"<text {' '.join(attrs)}>{escape(value)}</text>")

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: str = WHITE,
        stroke: str | None = BLACK,
        stroke_width: float = 2,
        rx: float = 0,
        dash: str | None = None,
    ) -> None:
        attrs = [f'x="{number(x)}"', f'y="{number(y)}"', f'width="{number(width)}"', f'height="{number(height)}"']
        if rx:
            attrs.append(f'rx="{number(rx)}"')
        attrs.append(f'fill="{fill}"')
        if stroke:
            attrs += [f'stroke="{stroke}"', f'stroke-width="{number(stroke_width)}"']
        if dash:
            attrs.append(f'stroke-dasharray="{dash}"')
        self.add(f"<rect {' '.join(attrs)}/>")

    def line(self, x1: float, y1: float, x2: float, y2: float, stroke: str = BLACK, width: float = 1.6, marker: bool = False) -> None:
        attrs = [
            f'x1="{number(x1)}"',
            f'y1="{number(y1)}"',
            f'x2="{number(x2)}"',
            f'y2="{number(y2)}"',
            f'stroke="{stroke}"',
            f'stroke-width="{number(width)}"',
        ]
        if marker:
            attrs.append('marker-end="url(#arrow)"')
        self.add(f"<line {' '.join(attrs)}/>")

    def circle(self, cx: float, cy: float, r: float, fill: str, stroke: str | None = None, stroke_width: float = 1) -> None:
        attrs = [f'cx="{number(cx)}"', f'cy="{number(cy)}"', f'r="{number(r)}"', f'fill="{fill}"']
        if stroke:
            attrs += [f'stroke="{stroke}"', f'stroke-width="{number(stroke_width)}"']
        self.add(f"<circle {' '.join(attrs)}/>")

    def render(self) -> str:
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" role="img" aria-labelledby="diagram-title diagram-desc">'
        )
        title = f'  <title id="diagram-title">{escape(self.title)}</title>'
        desc = f'  <desc id="diagram-desc">{escape(self.description)}</desc>'
        background = f'  <rect width="{self.width}" height="{self.height}" fill="{WHITE}"/>'
        return "\n".join([head, title, desc, "", "  <defs>", MARKER, "  </defs>", "", background, *self.lines, "</svg>", ""])


MARKER = (
    '    <marker id="arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">\n'
    '      <path d="M0 0 L10 5 L0 10 z" fill="#000000"/>\n'
    "    </marker>"
)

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
    # height: content flows from the top; mirror the baseline walk below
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


def paint_chips(svg: Svg, station: dict, x: float, y: float, width: float) -> None:
    chips = station.get("chips", [])
    if not chips:
        return
    chip_y = y + 14
    right = x + width - 22
    for chip in reversed(chips):
        chip_w = text_width(chip, 10.5) + 48
        left = right - chip_w
        svg.rect(left, chip_y, chip_w, 24, rx=12, stroke_width=1.2)
        svg.text(left + chip_w / 2, chip_y + 16, chip, 10.5, anchor="middle")
        right = left - 10


def paint_store(svg: Svg, cx: float, top: float, store: dict) -> None:
    rx, ry, body = 66, 9, 28
    svg.add(
        f'<path d="M{number(cx - rx)} {number(top)} v{number(body)} '
        f'a{number(rx)} {number(ry)} 0 0 0 {number(2 * rx)} 0 v-{number(body)}" '
        f'fill="{WHITE}" stroke="{BLACK}" stroke-width="1.6"/>'
    )
    svg.add(
        f'<ellipse cx="{number(cx)}" cy="{number(top)}" rx="{number(rx)}" ry="{number(ry)}" '
        f'fill="{WHITE}" stroke="{BLACK}" stroke-width="1.6"/>'
    )
    svg.text(cx, top + 16, store["label"], 12, bold=True, anchor="middle")
    if store.get("detail"):
        svg.text(cx, top + 29, store["detail"], 10.5, fill=MUTED, anchor="middle")


def paint_station(svg: Svg, station: dict) -> None:
    x, y, width, height = station_box(station)
    dark = station.get("tone") == "dark"
    fill = BLACK if dark else WHITE
    stroke = None if dark else station.get("stroke", BLACK)
    svg.rect(x, y, width, height, fill=fill, stroke=stroke, stroke_width=station.get("stroke_width", 2), rx=station.get("rx", 10))

    ink = WHITE if dark else BLACK
    sub = FAINT if dark else BODY
    pad = station.get("pad", 20)

    paint_chips(svg, station, x, y, width)

    if station.get("system"):
        system_size = station.get("system_size", 24)
        baseline = y + 16 + 0.75 * system_size
        svg.text(x + pad, baseline, station["system"], system_size, fill=ink, font=SERIF)
    else:
        baseline = None

    # the step row: a numbered circle plus the label lines beside it
    cursor = (baseline + 28) if baseline is not None else (y + 26)
    if station.get("step") is not None:
        radius = 12.5 if station.get("system") else 13
        numeral_size = 13.5 if station.get("system") else 14
        cx = x + 24
        svg.circle(cx, cursor, radius, fill=ink)
        svg.text(cx, cursor + numeral_size * 0.36, str(station["step"]), numeral_size, fill=fill, bold=True, anchor="middle")
        label_size = station.get("label_size", 16)
        for index, line in enumerate(station.get("label", [])):
            svg.text(cx + 22, cursor + 6 + index * 20, line, label_size, fill=ink)
    elif station.get("label"):
        for index, line in enumerate(station.get("label", [])):
            svg.text(x + pad, cursor + index * 19, line, station.get("label_size", 16), fill=ink)

    last = cursor + 6 + 20 * max(0, len(station.get("label", [])) - 1)

    detail_size = station.get("detail_size", 13.5)
    for index, line in enumerate(station.get("detail", [])):
        svg.text(x + pad, last + 26 + index * 19, line, detail_size, fill=sub)

    last = last + (26 + 19 * (len(station.get("detail", [])) - 1) if station.get("detail") else 0)

    for index, line in enumerate(station.get("mono", [])):
        svg.text(x + pad, last + 26 + index * 18, line, 11, fill=ink, font=MONO)

    if station.get("mono"):
        last += 26 + 18 * (len(station["mono"]) - 1)

    for index, line in enumerate(station.get("lines", [])):
        svg.text(x + pad, last + 26 + index * 18, line, 12.5, fill=ink)

    if station.get("lines"):
        last += 26 + 18 * (len(station["lines"]) - 1)

    if station.get("panel"):
        panel = station["panel"]
        panel_y = last + 16
        svg.rect(x + pad, panel_y, width - 2 * pad, 40, fill=BLACK, stroke=None, rx=6)
        svg.text(x + pad + 12, panel_y + 21, panel["title"], 15, fill=WHITE, font=SERIF)
        if panel.get("subtitle"):
            svg.text(x + pad + 12, panel_y + 34, panel["subtitle"], 10.5, fill=FAINT)
        last = panel_y + 40

    badges = station.get("badges", [])
    if badges:
        columns = station.get("badge_columns", 4)
        badge_w = 60
        gap = 8
        start = last + 12
        for index, badge in enumerate(badges):
            row, column = divmod(index, columns)
            bx = x + pad + column * (badge_w + gap)
            by = start + row * 22
            svg.rect(bx, by, badge_w, 16, rx=8, stroke_width=1)
            svg.text(bx + badge_w / 2, by + 11.5, badge, 10.5, anchor="middle")
        last = start + 22 * ((len(badges) + columns - 1) // columns)

    if station.get("note"):
        svg.text(x + pad, last + 18, station["note"], 11, fill=MUTED)

    if station.get("store"):
        paint_store(svg, x + width / 2, y + height - 45, station["store"])


# --- Arrows ----------------------------------------------------------------


def station_index(stations: dict[str, dict]) -> dict[str, tuple[float, float, float, float]]:
    return {key: station_box(value) for key, value in stations.items()}


def paint_arrow(svg: Svg, arrow: dict, boxes: dict[str, tuple[float, float, float, float]]) -> None:
    if "points" in arrow:
        (x1, y1), (x2, y2) = arrow["points"]
    else:
        fx, fy, fw, fh = boxes[arrow["from"]]
        tx, ty, tw, th = boxes[arrow["to"]]
        gap = 8
        if arrow.get("y") is not None:
            y = arrow["y"]
            if fx + fw <= tx:
                x1, x2 = fx + fw, tx - gap
            elif tx + tw <= fx:
                x1, x2 = fx, tx + tw + gap
            else:
                x1, x2 = fx + fw, tx
            svg.line(x1, y, x2, y, width=1.6, marker=True)
            label_x = arrow.get("label_x", (x1 + x2) / 2)
            svg.text(label_x, y - 12, arrow["label"], arrow.get("label_size", 11), fill=MUTED, anchor=arrow.get("label_anchor", "middle"))
            return
        if arrow.get("x") is not None:
            x = arrow["x"]
            if fy + fh <= ty:
                y1, y2 = fy + fh, ty - gap
            elif ty + th <= fy:
                y1, y2 = fy, ty + th + gap
            else:
                y1, y2 = fy + fh, ty
            svg.line(x, y1, x, y2, width=1.6, marker=True)
            svg.text(
                arrow.get("label_x", x + 10), arrow.get("label_y", (y1 + y2) / 2), arrow["label"], arrow.get("label_size", 12), fill=MUTED
            )
            return
        # automatic: pick the facing sides and centre on the overlap
        if fx + fw <= tx:
            y = max(fy, ty) + (min(fy + fh, ty + th) - max(fy, ty)) / 2
            x1, x2 = fx + fw, tx - gap
        elif tx + tw <= fx:
            y = max(fy, ty) + (min(fy + fh, ty + th) - max(fy, ty)) / 2
            x1, x2 = fx, tx + tw + gap
        elif fy + fh <= ty:
            x = max(fx, tx) + (min(fx + fw, tx + tw) - max(fx, tx)) / 2
            y1, y2 = fy + fh, ty - gap
            svg.line(x, y1, x, y2, width=1.6, marker=True)
            svg.text(
                arrow.get("label_x", x + 10), arrow.get("label_y", (y1 + y2) / 2), arrow["label"], arrow.get("label_size", 12), fill=MUTED
            )
            return
        else:
            x1, y1 = fx + fw / 2, fy + fh / 2
            x2, y2 = tx + tw / 2, ty + th / 2
        svg.line(x1, y, x2, y, width=1.6, marker=True)
        svg.text(
            arrow.get("label_x", (x1 + x2) / 2),
            arrow.get("label_y", y - 12),
            arrow["label"],
            arrow.get("label_size", 11),
            fill=MUTED,
            anchor=arrow.get("label_anchor", "middle"),
        )
        return
    svg.line(x1, y1, x2, y2, width=arrow.get("width", 1.6), marker=True)
    if arrow.get("label"):
        svg.text(
            arrow.get("label_x", (x1 + x2) / 2),
            arrow.get("label_y", min(y1, y2) - 12),
            arrow["label"],
            arrow.get("label_size", 11),
            fill=MUTED,
            anchor=arrow.get("label_anchor", "middle"),
        )


# --- Free elements ---------------------------------------------------------


def paint_planned(svg: Svg, planned: dict) -> None:
    x, y = planned.get("at", [64, 660])
    width, height = planned.get("size", [430, 150])
    svg.rect(x, y, width, height, rx=10, stroke="#777777", stroke_width=1.5, dash="6 5")
    svg.text(x + 22, y + 36, planned.get("title", "Planned"), 20, fill=BODY, font=SERIF, italic=True)
    for index, line in enumerate(planned.get("lines", [])):
        svg.text(x + 22, y + 68 + index * 22, line, 13.5, fill=MUTED)
    if planned.get("note"):
        svg.text(x + 22, y + height - 16, planned["note"], 11, fill="#777777")


LEGEND_GAP = 30


def paint_legend(svg: Svg, legend: dict) -> None:
    x, y = legend.get("at", [530, 680])
    for item in legend.get("items", []):
        kind = item.get("kind", "swatch")
        if kind == "store":
            svg.add(f'<path d="M{number(x)} {number(y + 4)} v8 a10 3 0 0 0 20 0 v-8" fill="{WHITE}" stroke="{BLACK}" stroke-width="1.2"/>')
            svg.add(
                f'<ellipse cx="{number(x + 10)}" cy="{number(y + 4)}" rx="10" ry="3" fill="{WHITE}" stroke="{BLACK}" stroke-width="1.2"/>'
            )
            marker_width, label_gap = 20, 10
        elif kind == "dashed":
            svg.rect(x, y, 12, 12, stroke="#777777", stroke_width=1.2, dash="3 2")
            marker_width, label_gap = 12, 8
        else:
            tone = item.get("tone", "light")
            svg.rect(x, y, 12, 12, fill=BLACK if tone == "dark" else WHITE, stroke=None if tone == "dark" else BLACK, stroke_width=1.4)
            marker_width, label_gap = 12, 8
        svg.text(x + marker_width + label_gap, y + 11, item["label"], 11, fill=BODY)
        x += marker_width + label_gap + text_width(item["label"], 11) + LEGEND_GAP


def paint_note(svg: Svg, note: dict) -> None:
    x, y = note.get("at", [530, 744])
    for index, line in enumerate(note.get("quote", [])):
        svg.text(x, y + index * 24, line, 17, fill="#222222", font=SERIF, italic=True)
    if note.get("line"):
        svg.text(x, note.get("line_y", y + 50), note["line"], 11.5, fill=MUTED)


def paint_wordmark(svg: Svg, wordmark: dict) -> None:
    x, y = wordmark.get("at", [1156, 730])
    width, height = wordmark.get("size", [180, 64])
    svg.rect(x, y, width, height, fill=BLACK, rx=4)
    svg.text(x + width / 2, y + height / 2 + 9, wordmark.get("text", "the underdoc."), 24, fill=WHITE, font=SERIF, anchor="middle")


# --- Document --------------------------------------------------------------


def build(spec: dict) -> str:
    width, height = spec.get("canvas", [1400, 900])
    margin = spec.get("margin", 64)
    svg = Svg(width, height, spec["title"], spec.get("description", spec.get("subtitle", "")))

    svg.text(margin, 78, spec["title"], TITLE_SIZE, font=SERIF)
    if spec.get("subtitle"):
        svg.text(margin, 110, spec["subtitle"], SUBTITLE_SIZE, fill=MUTED)
    svg.line(margin, 130, width - margin, 130, width=1.2)

    stations: dict[str, dict] = {}
    for section in spec.get("sections", []):
        for station in section.get("stations", []):
            stations[station["id"]] = station
            paint_station(svg, station)

    boxes = station_index(stations)
    for arrow in spec.get("arrows", []):
        paint_arrow(svg, arrow, boxes)

    if spec.get("planned"):
        paint_planned(svg, spec["planned"])
    if spec.get("legend"):
        paint_legend(svg, spec["legend"])
    if spec.get("note"):
        paint_note(svg, spec["note"])
    if spec.get("wordmark"):
        paint_wordmark(svg, spec["wordmark"])

    return svg.render()


def render_png(svg_path: Path, png_path: Path, width: int = 1600) -> bool:
    """Render the SVG to a PNG with macOS qlmanage; return False when it is unavailable."""
    qlmanage = shutil.which("qlmanage")
    if qlmanage is None:
        print(f"qlmanage not found: wrote {svg_path} only, no PNG rendered")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [qlmanage, "-t", "-s", str(width), "-o", tmp, str(svg_path.resolve())], check=False, capture_output=True, text=True
        )
        produced = Path(tmp) / f"{svg_path.name}.png"
        if result.returncode != 0 or not produced.exists():
            print(f"qlmanage failed to render {svg_path}: {result.stderr.strip() or result.stdout.strip()}", file=sys.stderr)
            return False
        png_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(produced, png_path)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="JSON spec of the diagram")
    parser.add_argument("--svg", type=Path, help="where to write the SVG")
    parser.add_argument("--png", type=Path, help="where to write the PNG (needs qlmanage)")
    args = parser.parse_args(argv)

    spec = json.loads(args.spec.read_text())
    svg_text = build(spec)
    svg_path = args.svg or args.spec.with_suffix(".svg")
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.write_text(svg_text)
    print(f"wrote {svg_path}")

    if args.png:
        render_png(svg_path, args.png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
