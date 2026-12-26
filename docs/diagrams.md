# Diagrams

Every diagram in this repo uses one monochrome style: black ink on white, a serif
voice with sans-serif metadata, and a dotted outline for anything that is not built
yet. Nothing is styled by hand. `scripts/diagram.py` renders a JSON spec to an
HTML/CSS page and screenshots it at the exact canvas size with headless Chrome, so a
diagram is data you can review, diff and edit like code.

The one exception is the picture at the top of the README,
[docs/assets/underdoc-system.png](assets/underdoc-system.png): white on black, drawn
outside this repo and not generated from a spec.

The reference spec is [specs/underdoc-architecture.json](../specs/underdoc-architecture.json);
it produces [docs/assets/underdoc-architecture.html](assets/underdoc-architecture.html)
and its PNG. [docs/assets/underdoc-architecture.svg](assets/underdoc-architecture.svg)
stays as the content reference for that diagram.

## When to use this style

Use it for architecture and flow diagrams in docs, READMEs and posts: systems as
white boxes, human steps as black boxes, numbered steps in order, data stores as
cylinders. Use the cover canvas for article covers and social pieces. Do not use it
for charts of numbers (a plot is not a diagram) or for decoration. The brand is
monochrome and typographic: no color, no gradients, no emoji, no stock imagery.

## Style constants

The design system is [docs/assets/underdoc.css](assets/underdoc.css), ported from
the Underdoc brand: `EB Garamond` for the voice, `Inter` for metadata, with local
fallbacks (`Georgia`, `Helvetica Neue`) when the webfonts are not installed. The
palette is only black `#000`, white `#fff` and off-black `#1A1A1A` (plus the greys
`#555`, `#444`, `#cfcfcf` and `#777` for secondary text and the planned outline).

Two canvas presets share the same system:

| Preset | Size | Use |
| --- | --- | --- |
| `architecture` | 1400x900 | architecture and flow diagrams, 64px margins |
| `cover` | 1080x1350 | article covers, 90px margins, poster type scale |

The architecture scale: title 44px serif, subtitle 17px sans `#555`, system names
24px serif, step labels 16px sans, details 13.5px `#444`, chips 24px tall at 10.5px,
arrows 1.6px black with a triangular head, data stores as a cylinder. The cover
preset raises the same tokens (title 72px, labels 30px, details 22px).

## Spec format

A spec is one JSON object. It is flat on purpose: each station is one box, and
each key is one thing drawn inside it.

| Key | What it is |
| --- | --- |
| `canvas` | `"architecture"` (default), `"cover"`, `[width, height]`, or a `WxH` string |
| `margin` | Left/right margin for the header; the preset picks the default |
| `title`, `subtitle` | Header text. `title` is required |
| `description` | Unused visually; kept for a future accessible output |
| `sections` | List of `{ "id", "stations": [...] }`. A section is just a reading group; it does not draw anything |
| `arrows` | List of arrows between stations (or explicit points) |
| `planned` | The dashed "not built yet" box: `at`, `size`, `title`, `lines`, `note` |
| `legend` | `at` plus `items`, each `{ "kind": "swatch"|"store"|"dashed", "tone": "dark"|"light", "label" }` |
| `note` | The pull quote: `at`, `quote` lines, `line`, `line_y` |
| `wordmark` | `at`, `size`, `text`; the black wordmark box |

A station:

| Key | What it is |
| --- | --- |
| `id` | Unique name, used by arrows. Required |
| `at`, `size` | `[x, y]` and `[width, height]`. `size` is computed from the content when omitted |
| `tone` | `light` (white box) or `dark` (black box) |
| `rx`, `stroke_width`, `pad` | Geometry details, default 10, 2, 20 |
| `system` | System name in serif, e.g. `Underdoc MCP server` |
| `system_size` | Default from the canvas preset |
| `chips` | Small pills in the header, e.g. `["FastMCP", "uv"]` |
| `step` | The numbered circle |
| `label` | Lines beside the step circle (or alone when there is no step) |
| `label_size` | Overrides the preset size |
| `detail` | Smaller secondary lines, e.g. `["writes research.md,"]` |
| `detail_size` | Overrides the preset size |
| `mono` | Monospace lines, e.g. a tool name |
| `lines` | Full-contrast lines for a dark box (accept / revise / cancel) |
| `panel` | A black inner block: `{ "title", "subtitle" }` |
| `badges` | Small pills in a grid, e.g. the eight gate ids |
| `note` | One small line under the content |
| `store` | A data store: `{ "label", "detail" }` |

An arrow is `{ "from", "to", "label" }` with station ids. The renderer picks the
facing sides and centres the line on the boxes' overlap. Optional overrides:
`y` (horizontal arrow), `x` (vertical arrow), `label_x`, `label_y`, `label_size`,
`label_anchor`, or an explicit `points` list of two `[x, y]` pairs.

## Worked example

```json
{
  "canvas": [800, 360],
  "title": "How a draft is made",
  "subtitle": "Two steps, one system.",
  "sections": [
    {
      "id": "row",
      "stations": [
        {"id": "brief", "at": [64, 140], "tone": "dark", "step": 1,
         "label": ["I write the brief"], "detail": ["the angle and the sources"]},
        {"id": "writer", "at": [360, 130], "system": "Brown", "step": 2,
         "label": ["Writes the draft"], "detail": ["against voice/."],
         "store": {"label": "Postgres", "detail": "draft state"}}
      ]
    }
  ],
  "arrows": [{"from": "brief", "to": "writer", "label": "brief"}],
  "wordmark": {"at": [556, 232], "size": [180, 64], "text": "the underdoc."}
}
```

```bash
uv run python scripts/diagram.py specs/underdoc-architecture.json \
  --html docs/assets/underdoc-architecture.html \
  --png docs/assets/underdoc-architecture.png
# or the cover canvas: --canvas cover
```

## Renderer note

The PNG is a headless Chrome screenshot at the exact canvas size, with
`--force-device-scale-factor=2` so the image is crisp:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless \
  --screenshot=out.png --window-size=1400,900 \
  --force-device-scale-factor=2 --hide-scrollbars page.html
```

The script finds Chrome itself and writes both files; when Chrome is not installed
it prints one line and leaves the HTML. If Chrome refuses a flag, the script retries
with `--headless=new` and says which mode it used. On another machine, any Chrome or
Chromium build works; the HTML is self-contained, so it can also be printed to PDF.

Text and layout always come from HTML/CSS. Use Nano Banana only for non-text
imagery (cover backgrounds, an illustration) and place the result as a background
layer; never let it draw the words. The brand rules for that imagery are in the
brand notes: monochrome, editorial noir, generous negative space, no stock photos,
no glossy 3D, no gradients, no emoji.

## Honesty rule

Every label is a real component or step: no box for something that does not exist,
no arrow for a flow that does not happen, and nothing planned drawn solid. Planned
work is dashed and says so. If a label needs to be rounded or simplified to fit,
simplify the words, never the facts.
