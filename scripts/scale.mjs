export const meta = {
  purpose: "Which scale a view or page is drawn at, checked: the scale written on it (or in the title block, with 1:50 @ A1 turned into the scale on this paper), and every written figure measured against the line it sits on. A title block's scale is a guess until the figures agree.",
  params: { set: "the drawing set (with view)", view: "the view's name", pdf: "or a PDF (with page)", page: "the page, from 1" },
  returns: "{scale (the one the kit reads with now), scaleFrom, written, writtenWhere, figures, byScale (standard scales and how many figures fit each), agreeAt (the ratio most figures agree on), verdict, disagree}",
  example: 'await scripts.run("scale", { pdf: "plans/house.pdf", page: 3 })',
};

export default async function ({ drawings }, { set, view, pdf, page } = {}) {
  const target = view ? { set: set ?? ".", view } : { pdf, page: Number(page ?? 1) };
  const r = await drawings.scale(target);
  return { pdf: r.pdf, page: r.page, view: r.view, scale: r.scale, scaleFrom: r.scaleFrom, written: r.written, writtenWhere: r.writtenWhere,
    figures: r.figures, byScale: r.byScale, agreeAt: r.agreeAt, verdict: r.verdict, disagree: r.disagree };
}
