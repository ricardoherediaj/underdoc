"""Convert a Markdown draft body into Substack's ProseMirror document (s3-004).

The body is Markdown because that is what Brown writes. Images are written as
``![alt](path)`` on their own line; their ``src`` stays the local path here and
is replaced with the uploaded Substack URL by :func:`apply_uploads`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from html import escape

from markdown_it import MarkdownIt
from markdown_it.token import Token

from .substack import SubstackError, UploadedImage

IMAGE_NODE = "image2"
_PARSER = MarkdownIt("commonmark")


@dataclass
class ParsedBody:
    document: dict[str, object]
    image_paths: list[str] = field(default_factory=list)


def parse_body(markdown: str) -> ParsedBody:
    """Turn Markdown into a Substack document, collecting the image paths in order."""
    tokens = _PARSER.parse(markdown)
    nodes = _blocks(tokens)
    if not nodes:
        raise SubstackError("the draft body is empty: write some Markdown before creating the draft")
    document: dict[str, object] = {"type": "doc", "content": nodes}
    return ParsedBody(document=document, image_paths=_image_paths(document))


def apply_uploads(document: dict[str, object], uploads: dict[str, UploadedImage]) -> dict[str, object]:
    """Point every image node at its uploaded URL and fill the size attrs the editor writes."""
    for node in _walk(document):
        if node.get("type") != IMAGE_NODE:
            continue
        attrs = node.setdefault("attrs", {})
        uploaded = uploads[str(attrs["src"])]
        attrs["src"] = uploaded.url
        attrs["bytes"] = uploaded.bytes
        attrs["width"] = uploaded.width
        attrs["height"] = uploaded.height
    return document


def render_export_html(markdown: str, *, title: str, image_sources: dict[str, str]) -> str:
    """Render the body as a standalone HTML page that pastes cleanly into the Substack editor.

    Used when the Substack API is unavailable. ``image_sources`` maps each image path
    as written in the Markdown to the local reference the page should use instead.
    """
    tokens = _PARSER.parse(markdown)
    for token in tokens:
        for child in token.children or []:
            if child.type == "image":
                src = str(child.attrGet("src") or "")
                child.attrSet("src", image_sources.get(src, src))
    article = _PARSER.renderer.render(tokens, _PARSER.options, {})
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(title)}</title>\n"
        "</head>\n<body>\n"
        f"{article}"
        "</body>\n</html>\n"
    )


def _blocks(tokens: list[Token], start: int = 0, end: int | None = None) -> list[dict[str, object]]:
    end = len(tokens) if end is None else end
    nodes: list[dict[str, object]] = []
    i = start
    while i < end:
        token = tokens[i]
        if token.type == "heading_open":
            nodes.append(
                {
                    "type": "heading",
                    "attrs": {"level": int(token.tag[1])},
                    "content": _inline(tokens[i + 1].children or []),
                }
            )
            i += 3
        elif token.type == "paragraph_open":
            nodes.extend(_paragraph(tokens[i + 1].children or []))
            i += 3
        elif token.type in ("bullet_list_open", "ordered_list_open"):
            close = _matching_close(tokens, i)
            items = _list_items(tokens, i + 1, close)
            if token.type == "bullet_list_open":
                nodes.append({"type": "bullet_list", "content": items})
            else:
                order = int((token.attrs or {}).get("start", 1))
                nodes.append({"type": "ordered_list", "attrs": {"order": order}, "content": items})
            i = close + 1
        elif token.type == "blockquote_open":
            close = _matching_close(tokens, i)
            nodes.append({"type": "blockquote", "content": _blocks(tokens, i + 1, close)})
            i = close + 1
        elif token.type == "fence":
            node: dict[str, object] = {
                "type": "highlighted_code_block",
                "content": [{"type": "text", "text": token.content}],
            }
            language = token.info.strip().split()[0] if token.info.strip() else ""
            if language:
                node["attrs"] = {"language": language}
            nodes.append(node)
            i += 1
        elif token.type == "hr":
            nodes.append({"type": "horizontal_rule"})
            i += 1
        else:
            raise SubstackError(f"unsupported Markdown element in the draft body: {token.type}")
    return nodes


def _list_items(tokens: list[Token], start: int, end: int) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    i = start
    while i < end:
        if tokens[i].type == "list_item_open":
            close = _matching_close(tokens, i)
            items.append({"type": "list_item", "content": _blocks(tokens, i + 1, close)})
            i = close + 1
        else:
            i += 1
    return items


def _paragraph(children: list[Token]) -> list[dict[str, object]]:
    images = [child for child in children if child.type == "image"]
    if images:
        text = "".join(child.content for child in children if child.type == "text").strip()
        if len(images) > 1 or text:
            raise SubstackError("an image must be alone on its line in the draft body")
        image = images[0]
        image_attrs = image.attrs or {}
        return [
            {
                "type": "captionedImage",
                "content": [
                    {
                        "type": IMAGE_NODE,
                        "attrs": {
                            "src": image_attrs.get("src", ""),
                            "alt": image.content or image_attrs.get("alt") or None,
                            "fullscreen": False,
                            "imageSize": "normal",
                            "height": None,
                            "width": None,
                            "resizeWidth": 728,
                            "bytes": None,
                            "title": None,
                            "type": None,
                            "href": None,
                            "belowTheFold": False,
                            "internalRedirect": None,
                        },
                    }
                ],
            }
        ]
    content = _inline(children)
    return [{"type": "paragraph", "content": content} if content else {"type": "paragraph"}]


def _inline(children: list[Token]) -> list[dict[str, object]]:
    nodes: list[dict[str, object]] = []
    marks: list[dict[str, object]] = []
    for token in children:
        if token.type == "text":
            _text(nodes, token.content, marks)
        elif token.type in ("softbreak", "hardbreak"):
            nodes.append({"type": "hard_break"})
        elif token.type == "code_inline":
            _text(nodes, token.content, [*marks, {"type": "code"}])
        elif token.type == "strong_open":
            marks.append({"type": "strong"})
        elif token.type == "em_open":
            marks.append({"type": "em"})
        elif token.type == "link_open":
            marks.append({"type": "link", "attrs": {"href": (token.attrs or {}).get("href", "")}})
        elif token.type in ("strong_close", "em_close", "link_close"):
            marks.pop()
        elif token.type == "image":
            raise SubstackError("an image must be alone on its line in the draft body")
        else:
            raise SubstackError(f"unsupported Markdown element in the draft body: {token.type}")
    return nodes


def _text(nodes: list[dict[str, object]], text: str, marks: list[dict[str, object]]) -> None:
    if not text:
        return
    node: dict[str, object] = {"type": "text", "text": text}
    if marks:
        node["marks"] = [dict(mark) for mark in marks]
    nodes.append(node)


def _matching_close(tokens: list[Token], index: int) -> int:
    base = tokens[index].type.removesuffix("_open")
    depth = 0
    for i in range(index, len(tokens)):
        if tokens[i].type == f"{base}_open":
            depth += 1
        elif tokens[i].type == f"{base}_close":
            depth -= 1
            if depth == 0:
                return i
    raise SubstackError(f"unbalanced Markdown: {tokens[index].type} without a close")


def _walk(node: dict[str, object]) -> Iterator[dict[str, object]]:
    yield node
    content = node.get("content")
    if isinstance(content, list):
        for child in content:
            if isinstance(child, dict):
                yield from _walk(child)


def _image_paths(document: dict[str, object]) -> list[str]:
    paths: list[str] = []
    for node in _walk(document):
        if node.get("type") == IMAGE_NODE:
            attrs = node.get("attrs") or {}
            paths.append(str(attrs["src"]))
    return paths
