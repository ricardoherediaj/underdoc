import json
import xml.etree.ElementTree as ET

import diagram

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


def test_small_spec_renders_svg_with_title_steps_and_arrows():
    svg = diagram.build(SMALL_SPEC)
    ET.fromstring(svg)  # the output is well-formed XML
    assert "How a draft is made" in svg
    assert ">1</text>" in svg and ">2</text>" in svg
    assert "I write the brief" in svg and "Writes the draft" in svg
    assert ">brief</text>" in svg
    assert 'marker-end="url(#arrow)"' in svg


def test_station_without_size_is_sized_from_its_content():
    station = {"id": "one", "at": [10, 10], "step": 1, "label": ["A label"], "detail": ["More detail"]}
    x, y, width, height = diagram.station_box(station)
    assert (x, y) == (10, 10)
    assert width > 0 and height > 0


def test_png_step_is_skipped_without_qlmanage(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(diagram.shutil, "which", lambda name: None)
    svg_path = tmp_path / "diagram.svg"
    svg_path.write_text(diagram.build(SMALL_SPEC))
    png_path = tmp_path / "diagram.png"

    assert diagram.render_png(svg_path, png_path) is False
    assert not png_path.exists()
    assert "qlmanage not found" in capsys.readouterr().out


def test_main_writes_the_svg(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(diagram.shutil, "which", lambda name: None)
    spec_path = tmp_path / "small.json"
    spec_path.write_text(json.dumps(SMALL_SPEC))
    svg_path = tmp_path / "small.svg"

    assert diagram.main([str(spec_path), "--svg", str(svg_path), "--png", str(tmp_path / "small.png")]) == 0
    assert svg_path.exists()
    assert "How a draft is made" in svg_path.read_text()
    assert not (tmp_path / "small.png").exists()
