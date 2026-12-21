The caller wants a drawing set cataloged into views, its sheets listed, or a view registered to a model.

Cataloging:

1. `scripts.run("sheets", { set })` lists every page with its title block. A page reported as a scan has no
   lines to measure: catalog it, and say that exact readings need the CAD export.
2. For each page, `scripts.run("views", { pdf, page })` finds the views from where the lines cluster and draws
   them numbered on a picture. Look at the picture with `view(picture)`. Two views drawn close together can
   come as one box, and a dimension chain far from its view as a box of its own: fix the boxes by eye, in
   paper mm (`boxMm`: left, top, right, bottom).
3. Name each view (plan, section, elevation, detail, schedule) in lower case with hyphens, by what it is:
   `ground-floor`, `section-a-a`, `site`. Give it a `title` with the sheet number and revision, a `group` by
   area and view type, and the sheet's `status`, `sheet`, `revision`, `date` and `scale`. Leave the title
   block out.
4. A view that a later revision replaces gets `superseded_by` with the new view's name. Keep it.
5. `drawings.writeCatalog(set, views)` writes panels.json, a picture of every sheet and view, and index.html
   to browse them. The pictures are for finding views; sizes are read from the PDF.

Registering a view to a model (model metres, x to the right and y up):

1. Pick a point of the view the model's origin or a known point stands on: a corner of the building, a
   level line, a boundary peg. Read its place in the view's real mm from the lines, never from the model.
2. Pick a second point far from the first, read the same way, with its model position.
3. `drawings.registration(target, [{ sheet: [X, Y], model: [x, y] }, ...])` gives the corner and checks the
   second point (`offMm`, `lengthRatio`). Off by more than a few millimetres means a point is misread or the
   scale is wrong: read both points again before going on.
4. `drawings.register(target, points)` writes it: into a floorplan home.toml's `[plans.sheets.NAME]` when the
   set is a floorplan house, else into the view's entry in panels.json.

The answer lists what was written, with paths, each view's name and box, and anything left for the caller
(a scan, a view whose status is unclear, a point that did not check).
