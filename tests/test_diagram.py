import json

import diagram

CSS = diagram.DEFAULT_CSS.read_text()

SMALL_SPEC = {
    "canvas": [800, 360],
    "title": "How a draft is made",
    "subtitle": "Two steps, one system.",
    "description": "A brief goes to Brown, which writes the draft.",
    "sections": [
        {
            "id": "row",
            "stations": [
                {
                    "id": "brief",
                    "at": [64, 140],
                    "tone": "dark",
                    "step": 1,
                    "label": ["I write the brief"],
                    "detail": ["the angle and the sources"],
                },
                {
                    "id": "writer",
                    "at": [360, 130],
                    "system": "Brown",
                    "step": 2,
                    "label": ["Writes the draft"],
                    "detail": ["against voice/."],
                },
            ],
        }
    ],
    "arrows": [{"from": "brief", "to": "writer", "label": "brief"}],
}


def test_small_spec_renders_html_with_title_steps_and_arrows():
    html = diagram.build(SMALL_SPEC, CSS)
    assert html.startswith("<!doctype html>")
    assert "How a draft is made" in html
    assert 'class="numeral">1</span>' in html and 'class="numeral">2</span>' in html
    assert "I write the brief" in html and "Writes the draft" in html
    assert 'class="arrow"' in html and "rotate(" in html
    assert 'class="arrow-label"' in html and ">brief</span>" in html
    # the generated markup is balanced
    assert html.count("<div") == html.count("</div>")
    assert html.count("<span") == html.count("</span>")


def test_canvas_presets_and_override():
    assert diagram.canvas_size("architecture") == (1400, 900)
    assert diagram.canvas_size("cover") == (1080, 1350)
    assert diagram.canvas_size("800x600") == (800, 600)
    html = diagram.build({**SMALL_SPEC, "canvas": "cover"}, CSS)
    assert 'class="canvas cover"' in html
    assert "width:1080px;height:1350px" in html


def test_station_without_size_is_sized_from_its_content():
    station = {"id": "one", "at": [10, 10], "step": 1, "label": ["A label"], "detail": ["More detail"]}
    x, y, width, height = diagram.station_box(station)
    assert (x, y) == (10, 10)
    assert width > 0 and height > 0


def test_png_step_is_skipped_without_chrome(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(diagram, "find_chrome", lambda: None)
    html_path = tmp_path / "diagram.html"
    html_path.write_text(diagram.build(SMALL_SPEC, CSS))
    png_path = tmp_path / "diagram.png"

    assert diagram.render_png(html_path, png_path, 800, 360) is False
    assert not png_path.exists()
    assert "Chrome not found" in capsys.readouterr().out


def test_main_writes_the_html(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(diagram, "find_chrome", lambda: None)
    spec_path = tmp_path / "small.json"
    spec_path.write_text(json.dumps(SMALL_SPEC))
    html_path = tmp_path / "small.html"

    assert diagram.main([str(spec_path), "--html", str(html_path), "--png", str(tmp_path / "small.png")]) == 0
    assert html_path.exists()
    assert "How a draft is made" in html_path.read_text()
    assert not (tmp_path / "small.png").exists()
