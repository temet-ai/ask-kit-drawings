# Recipe: drawings kit

## What it answers

What an architect's or engineer's CAD drawing PDF says, read from the PDF's vectors: sizes and spans between
wall faces, wall thicknesses, openings, levels, stair risers, treads, rise and going, counts, written figures,
labels and notes, each with the sheet, status, revision and date it comes from. Which of two sheets that
disagree counts: the owner's word, then the highest status (CONSTRUCTION, TENDER, COUNCIL, INFORMATION),
then the later date. A drawing set's sheets and title blocks, and whether a page is a scan. Whether a sheet's
scale holds against its written dimensions. Cataloging a set into views, and registering a view to a model's
coordinates. Crops with a millimetre ruler, for the investigator to look at.

## What it needs

- Python 3.11 or newer (`tomllib`), and PyMuPDF, which `build.sh` installs into the kit's own `.venv` (with
  `uv` when present, else `python3 -m venv` and pip). ask-kit runs `build.sh` at install; the module runs it
  on first use when `.venv` is missing, which happens to a linked kit.
- Node, for the module, as every kit.
- It uses the network only while `build.sh` installs PyMuPDF, and needs no keys or other programs.

## What it reads and runs

- Reads PDFs, `panels.json` catalogs and floorplan `home.toml` files under the folder a question names.
- Every call runs `.venv/bin/python drawings.py <command> ...` once, with the caller's folder as its working
  folder, and parses the JSON it prints.
- Writes pictures (crops, sheet pictures, the views picture) to `$ASK_KIT_STATE/drawings`, or to a path the
  caller gives.
- With `act` only: writes `panels.json`, `sheets/`, `panels/` and `index.html` in a set's folder
  (`writeCatalog`), a view's registration into `panels.json` or a floorplan `home.toml` (`register`), and rows
  into a `reading.md` table (`record`). `acts` names these three, so the host withholds them otherwise, and the
  module also refuses them when `act` is false.

## Rebuild it from an empty folder

`drawings.py`, one Python file on PyMuPDF, prints JSON for each command. A `Sheet` holds one page with its
rotation applied (`page.rotation_matrix`; PyMuPDF gives text and drawings unrotated and renders rotated), its
text lines with box, direction and font size from `get_text("dict")`, and its straight pieces from
`get_cdrawings()` (lines, rectangle and quad edges, curves as chords) with pen width, colour, dash and OCG layer.
A `Catalog` finds a set's `panels.json` (in the folder, in `plans/`, or through a floorplan `home.toml`'s
`[plans] folder` and `pdfs`), resolves a view to its PDF and page (`pdf` and `page`, or floorplan's
`source: sheets/<slug>_p<n>.png`) and its box (`box_px` at 150 dpi, or `box_mm`), and its registration
(`home.toml [plans.sheets.NAME]` first, else `corner` in the entry). A `Target` is a view or a page, with its
scale from, in order: the caller, the registration, the entry's `scale` or a `1:N` in its status or title, the
one scale written on the view, the one in the title block; with none or several it fails and asks for one.
`1:N @ A1` on a smaller ISO paper becomes the scale on that paper; `1/4" = 1'-0"` is 1:48. Relative paths
count from `DRAWINGS_CWD`, a setting detected with `pwd` in the caller's folder, because the investigator's
REPL runs in a folder of its own. `~` in a floorplan home.toml's paths is expanded.

Commands: `text` (lines of text in real mm from the view's top left), `lines` (lines of one direction with
collinear pieces joined across gaps under 5.5 mm of paper, step, length, pen, colour, layer, dashed), `pens`
(pen, colour and layer totals), `crop` (the area rendered with a red ruler in real mm), `scale` (each written
dimension, millimetres or feet and inches, against the straight pieces under it, or a pair of pieces with the
figure in their gap; every standard metric or imperial scale within 2% is a vote, and the scale with most
figures wins, unless more figures agree with each other on a ratio that is no standard scale, which means the
sheet is printed at another size than drawn; that ratio is the median of the agreeing figures), `stair` (runs of three or more evenly spaced
parallel lines of one length and pen), `sheets` (paper size, line count, scan or not, the title block read by
words: a status word on a labelled line or a short line of its own, not in the title's font or left over from
a title, and a `NOT FOR CONSTRUCTION` stamp anywhere as INFORMATION; paper sizes ISO A and US; drawing number, revision, dates read day first (month first on US paper), scales
near the word scale), `find` (a regex on every page, with its title block, sorted by status rank then date),
`views` (straight pieces sampled onto a 2 mm grid, cells within 8 mm joined, lines longer than 60% of the
page left out and used as walls no view crosses (the frame, the title block's border), overlapping boxes merged, thin boxes such as dimension chains joined to the nearest view within
25 mm, labels from view words near each box, and a picture with the boxes numbered), `render`, `catalog` (read,
or with `--write` merge views by name, write `panels.json` in floorplan's form, the pictures and `index.html`),
`register` (the corner from the first point, every other point checked, and the length ratio between them).

`drawings.mjs` exports `make({ kitDir, cwd, act })` returning the `drawings` global: one method per command,
targets as `{ set, view }`, `{ pdf, page }` or strings (`plan.pdf#2`, `set#view`), lists capped, crops named by a
hash of the target and box, and `record` written in JS (rows inserted after the last table row). Six scripts in
`scripts/` (sheets, find, measure, stair, scale, views), two roles (drawing-reader, cataloger), two skills
(stairs, two-sheets). `instructions.md` carries the reading rules from floorplan's lessons: crop wide first,
measure between two faces, a figure and its lines must agree, pens tell layers apart, step lines are risers,
dash-dot lines are above the cut, the title block's scale is a guess until checked, read every sheet before
calling a difference, the rule for which sheet counts, and never anchor on a model.

## Bench

`bench/questions.json`: seven questions and one script run, of the kinds floorplan's sessions answered by hand
with its `drawing.py`, put to floorplan's example cottage (`bench/fixtures/weatherwax`) and to three shed sheets
that disagree (`bench/fixtures/ogg-shed`, drawn by `bench/make-fixtures.py`). Run `ask-kit kit test drawings`
from the kit folder: the questions name their sets by paths relative to it.
