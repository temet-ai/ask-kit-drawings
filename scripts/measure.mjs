export const meta = {
  purpose: "Everything needed to read a size in one box of a view: the written figures, the lines both ways with the steps between them and their pens, and the pens in the box (wall pens are usually the widest). For a wall's thickness, a span between two faces, where an opening starts and ends, a room's size.",
  params: { set: "the drawing set (with view)", view: "the view's name", pdf: "or a PDF (with page)", page: "the page, from 1", box: "[x0, y0, x1, y1] real mm from the view's top left (default the whole view)", min: "shortest line to list, real mm (default 200)", scale: "only when the kit's scale is wrong" },
  returns: "{scale, scaleFrom, figures:[{x, y, text, up}], up:[rows of lines running up the sheet], across:[rows of lines running across], pens:[{pen, realMm, pieces}]}",
  example: 'await scripts.run("measure", { set: "plans", view: "ground-floor", box: [1400, 1400, 13000, 2000] })',
};

export default async function ({ drawings }, { set, view, pdf, page, box, min = 200, scale } = {}) {
  const target = view ? { set: set ?? ".", view, scale } : { pdf, page: Number(page ?? 1), scale };
  const [t, v, h, p] = await Promise.all([
    drawings.text(target, { box, pattern: "\\d" , limit: 80 }),
    drawings.lines(target, { box, dir: "v", min, limit: 80 }),
    drawings.lines(target, { box, dir: "h", min, limit: 80 }),
    drawings.pens(target, { box }),
  ]);
  return {
    scale: t.scale, scaleFrom: t.scaleFrom, origin: t.origin, ...(t.registered ? { registered: t.registered } : {}),
    figures: t.rows.map(({ size, ...r }) => r),
    up: v.rows, across: h.rows, ...(v.more || h.more ? { more: "some lines are not shown: give a smaller box" } : {}),
    pens: p.pens.slice(0, 8).map((q) => ({ pen: q.pen, ...(q.layer ? { layer: q.layer } : {}), realMm: q.realMm, pieces: q.pieces })),
    rule: "Measure between two faces of a span, never from one face. A written figure and the steps between its lines must agree.",
  };
}
