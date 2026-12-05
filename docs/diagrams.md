# Diagrams

Every diagram in this repo uses one monochrome style: black ink on white, a serif
title, sans-serif labels, and a dotted outline for anything that is not built yet.
Nothing is styled by hand. `scripts/diagram.py` renders a diagram from a JSON spec,
so a diagram is data you can review, diff and edit like code.

The reference spec is [specs/underdoc-architecture.json](../specs/underdoc-architecture.json);
it produces [docs/assets/underdoc-architecture.svg](assets/underdoc-architecture.svg) and its PNG.

## When to use this style

Use it for architecture and flow diagrams in docs, READMEs and posts: systems as
white boxes, human steps as black boxes, numbered steps in order, data stores as
cylinders. Do not use it for charts of numbers (a plot is not a diagram) or for
decoration. The brand is monochrome and typographic: no color, no gradients,
no emoji, no stock imagery.

## Style constants

Canvas 1400x900 with 64px margins. Title in `Georgia, 'Times New Roman', serif`
44px `#000` at y=78; subtitle `'Helvetica Neue', Helvetica, Arial, sans-serif` 17px
`#555` at y=110; a 1.2px `#000` rule under the header. System boxes rx 10-12,
stroke `#000` width 2. Step circles r=13 with the numeral 14px bold (white numeral
on a black box, black numeral on a white box). System names in Georgia 24; step
labels Helvetica 16; detail text 13.5 `#444`; arrow labels 11 `#555`; arrows `#000`
1.6 with a triangular marker. Chips rx 12, height 24, 10.5px. Data stores: a path
plus an ellipse (rx 66, ry 9). Planned work: a dashed box. Wordmark bottom-right.
The palette is only `#000`, `#fff`, `#555`, `#444`, `#cfcfcf` (and `#777` for the
dotted "planned" outline).

## Spec format

A spec is one JSON object. It is flat on purpose: each station is one box, and
each key is one thing drawn inside it.

| Key | What it is |
| --- | --- |
| `canvas` | `[width, height]`, default `[1400, 900]` |
| `margin` | Left/right margin for the header, default 64 |
| `title`, `subtitle` | Header text. `title` is required |
| `description` | The accessible `<desc>`; defaults to the subtitle |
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
| `system_size` | Default 24 |
| `chips` | Small pills in the header, e.g. `["FastMCP", "uv"]` |
| `step` | The numbered circle |
| `label` | Lines beside the step circle (or alone when there is no step) |
| `label_size` | Default 16 |
| `detail` | Smaller secondary lines, e.g. `["writes research.md,"]` |
| `detail_size` | Default 13.5 |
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

Running the command below writes the SVG and, where QuickLook works, a 1600px-wide PNG:

```bash
uv run python scripts/diagram.py specs/underdoc-architecture.json \
  --svg docs/assets/underdoc-architecture.svg \
  --png docs/assets/underdoc-architecture.png
```

## Renderer note

The renderer is macOS QuickLook, `qlmanage -t -s 1600 -o <dir> <svg>`, which the
script calls when it exists. When it does not, the script prints one line and
leaves the SVG. In a container or CI use any SVG renderer instead
(`rsvg-convert`, `resvg`, Inkscape, or a headless browser) and keep the same
1600px width. In a headless macOS session qlmanage can produce blank thumbnails;
the committed PNG was rendered from the same SVG with headless Chrome for that
reason.

## Honesty rule

Every label is a real component or step: no box for something that does not exist,
no arrow for a flow that does not happen, and nothing planned drawn solid. Planned
work is dashed and says so. If a label needs to be rounded or simplified to fit,
simplify the words, never the facts.
