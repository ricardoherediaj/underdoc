"""s3-004: Markdown becomes Substack's document structure."""

import pytest

from src.utils.substack import SubstackError
from src.utils.substack_document import parse_body


def test_headings_paragraphs_and_inline_marks():
    parsed = parse_body("## A heading\n\nHello **world** and *you* with `code`.\n")

    assert parsed.document == {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "A heading"}]},
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Hello "},
                    {"type": "text", "text": "world", "marks": [{"type": "strong"}]},
                    {"type": "text", "text": " and "},
                    {"type": "text", "text": "you", "marks": [{"type": "em"}]},
                    {"type": "text", "text": " with "},
                    {"type": "text", "text": "code", "marks": [{"type": "code"}]},
                    {"type": "text", "text": "."},
                ],
            },
        ],
    }


def test_lists_quotes_code_and_rules():
    parsed = parse_body("- one\n- two\n\n1. first\n\n> quoted\n\n```python\nprint(1)\n```\n\n---\n")
    nodes = parsed.document["content"]

    assert [node["type"] for node in nodes] == [
        "bullet_list",
        "ordered_list",
        "blockquote",
        "highlighted_code_block",
        "horizontal_rule",
    ]
    assert nodes[0]["content"][0]["content"][0]["content"][0]["text"] == "one"
    assert nodes[1]["attrs"] == {"order": 1}
    assert nodes[2]["content"][0]["content"][0]["text"] == "quoted"
    assert nodes[3]["attrs"] == {"language": "python"}
    assert nodes[3]["content"] == [{"type": "text", "text": "print(1)\n"}]


def test_ordered_list_keeps_its_start_number():
    parsed = parse_body("3. third\n")

    assert parsed.document["content"][0]["attrs"] == {"order": 3}


def test_images_are_collected_in_order():
    parsed = parse_body("![one](a.png)\n\nText\n\n![two](b.jpg)\n")

    assert parsed.image_paths == ["a.png", "b.jpg"]
    image = parsed.document["content"][0]["content"][0]
    assert image["type"] == "image2"
    assert image["attrs"]["src"] == "a.png"
    assert image["attrs"]["alt"] == "one"


def test_image_mixed_with_text_is_refused():
    with pytest.raises(SubstackError, match="alone on its line"):
        parse_body("before ![x](a.png)\n")


def test_empty_body_is_refused():
    with pytest.raises(SubstackError, match="empty"):
        parse_body("   \n")


def test_html_is_refused_instead_of_dropped():
    with pytest.raises(SubstackError, match="html_block"):
        parse_body("<div>hi</div>\n")
