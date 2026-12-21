Settling two sheets that disagree: which reading counts, and what to report.

1. Read the thing again on every sheet that draws it, cropped wide and then close, before calling it a
   difference. Most "differences" are a misreading: a dimension taken from the wrong face, a label read as
   width when it gave depth, or a line from another layer.
2. Get each sheet's number, status, revision and date from `scripts.run("sheets", { set })`, or from a crop
   of its title block (`blockBoxMm`) when the title block reading is unclear.
3. The owner's word counts first. Then the highest status, in the order CONSTRUCTION, TENDER, COUNCIL,
   INFORMATION, and within one status the later date. A later sheet of a lower status does not beat an earlier
   one of a higher status.
4. Electrical, plumbing and garden sheets are often drawn after the plans and show the building as built more
   closely. Say so when such a sheet disagrees, but the rule still picks.
5. Report both readings, each with its sheet, status, revision and date, and which one the rule picks. Never
   settle it by a model or by what looks likely, and never call it a drawing error. When two sheets of the
   same status and date disagree, say that the owner decides.
