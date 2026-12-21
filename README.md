# ask-kit-drawings

An [ask-kit](https://github.com/temet-ai/ask-kit) kit that lets your coding agent's `ask` tool read architects'
and engineers' CAD drawings in PDF exactly. A cheap model reads the PDF's own lines and text, not pictures of
the sheets, outside your agent's context. It answers with sizes, levels, counts, stair geometry and notes, each
with the sheet, status and date it comes from. It also catalogs a drawing set into views, checks a sheet's
scale against its written dimensions, and registers a view to a model's coordinates. It works on any CAD
drawing set: a house, a shed, an extension, a fit-out.

It started as the drawing tools of [floorplan](https://github.com/temet-ai/floorplan), which builds a 3D model
of a house from its drawings. floorplan's first house was first measured off 150 dpi pictures of its sheets,
and its owner corrected the model 36 times in the first month, the stairs 9 times. Reading the PDF's lines
instead got every flight, landing and turn of the garage stair right on the first try.

Questions from its bench:

- How wide is the cottage's front door, and where along the street wall does the opening start and end?
- How many risers and treads does the stair to the loft have, and what are the rise and the going?
- The sheets give different lengths for the shed. Which length counts, from which sheet, and why?

## Install

You need [ask-kit](https://github.com/temet-ai/ask-kit#set-it-up) and Python 3.11 or newer (the reader uses `tomllib`). Installing runs
`build.sh`, which makes the kit's own Python environment in `.venv` with [PyMuPDF](https://pymupdf.readthedocs.io)
(with `uv` when it is on the machine, else `python3 -m venv` and pip).

Paste this into your agent:

```
Read ~/.config/ask-kit/AGENTS.md, then add this kit: github.com/temet-ai/ask-kit-drawings
```

Or run it yourself:

```sh
ask-kit kit install temet-ai/ask-kit-drawings        # shows what it reads, changes and runs
ask-kit kit install temet-ai/ask-kit-drawings --yes  # installs, builds .venv and enables it
```

Restart your agents so `ask` lists `drawings`.

## What it carries

| | |
|---|---|
| Scripts | `sheets` (every page of a set: number, title, status, revision, date and scale from the title block, scans, and the order the sheets count in), `find` (every sheet that writes a word or figure, in that order), `measure` (the figures, lines both ways and pens in one box), `stair` (a flight's step lines, spacing and width, the stair words near it, and a crop), `scale` (the written scale, checked against every written dimension), `views` (the views on a sheet, found from where its lines cluster, drawn numbered on a picture) |
| Roles | `drawing-reader` for facts off the drawings, returned as rows for a readings table with their sheets; `cataloger` for cataloging a set and registering a view |
| Skills | `stairs` and `two-sheets`: playbooks the investigator loads for a staircase and for two sheets that disagree |

Each script also runs with no model: `ask-kit run drawings sheets set=plans`, or
`ask(do: "drawings.sheets", params: { set: "plans" })` from an agent.

Imperial sheets work too: `1/4" = 1'-0"` is read as 1:48, and dimensions such as `12'-9 3/4"` are
checked against their lines like millimetre ones. The rule for which drawing counts is the owner's word first, then the highest status (CONSTRUCTION, TENDER,
COUNCIL, INFORMATION), then the later date. The kit reads status, revision and date from each title block,
and lists sheets in that order.

## What it can change

Reading writes only pictures: crops with a millimetre ruler, sheet pictures and the views picture, into the
ask-kit state folder (`drawings/`), or to a path the caller gives. These need the ask to act (`act: true`):

- `drawings.writeCatalog`: writes `panels.json` in the drawing set's folder, a picture of every sheet
  (`sheets/`) and of every view (`panels/<group>/<name>.png`), and `index.html` to browse them;
- `drawings.register`: writes a view's corner and scale into its `panels.json` entry, or into
  `[plans.sheets.<view>]` of a floorplan `home.toml`;
- `drawings.record`: adds rows to a readings table (`reading.md`: What, Value, Sheet).

## A drawing set

A set is a folder of PDFs. Its catalog is `panels.json` in that folder (or in `plans/` below it), one entry per
view, in floorplan's form, so floorplan's own tools read a catalog the kit writes:

```json
{"name": "ground-floor", "title": "Ground floor, W-01", "group": "floor-plans", "source": "sheets/weatherwax-cottage_p1.png",
 "box_px": [236, 118, 1535, 1180], "status": "CONSTRUCTION", "pdf": "weatherwax-cottage.pdf", "page": 1, "scale": 50}
```

`box_px` is left, top, width and height in a 150 dpi picture of the sheet. A view a later revision replaces gets
`superseded_by`. Positions in every answer are real millimetres from the view's top left corner, x to the right
and y down. A registered view also gives model metres, x to the right and y up:
`x = corner x + X / 1000`, `y = corner y - Y / 1000`.

A set with no catalog is still read, page by page. A floorplan house folder works as a set: the kit finds its
catalog and registrations through `home.toml`.

## Without ask-kit

`drawings.py` is the whole reader, and runs on its own with any Python that has PyMuPDF:

```sh
.venv/bin/python drawings.py --help
.venv/bin/python drawings.py lines plans --view ground-floor --box 0,0,6000,4000 --dir v --min 600
```

## How well it works

`bench/questions.json` holds seven questions and one script run, put to two made-up drawing sets in
`bench/fixtures`: Weatherwax Cottage (floorplan's example, three A3 sheets with a catalog) and Nanny Ogg's
shed (three sheets of different statuses and dates, drawn by `bench/make-fixtures.py`). On 21 December 2026
it passed 8 of 8 on Gemini 4 Hydrogen (low), with a median of 24 s and 4 REPL cells a question.
`node test/drawings.test.mjs` runs the scripts and the acting calls on the fixtures with no model.

The reader was also tried on a real 17-page US construction document set exported from CAD (houseplans.com's
sample, not in this repository): rotated Letter pages with up to 36,000 drawn pieces each. It read every
sheet's number and date, its `NOT FOR CONSTRUCTION` stamp, and its `1/4" = 1'-0"` scale. Its written
dimensions agree with each other at 1:157.1, which is 1:48 drawn for a 36-inch sheet and printed on 11-inch
Letter: the scale check says the sheets are printed smaller than drawn and gives that ratio to read them with.
