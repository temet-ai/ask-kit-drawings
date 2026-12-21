export const meta = {
  purpose: "The views on one sheet (plans, sections, elevations, details, the title block), found from where its lines cluster, each with a box, its labels and scales, plus a picture of the sheet with every box drawn and numbered, and the views already cataloged on that page. The first step of cataloging a set.",
  params: { pdf: "the PDF", page: "the page, from 1 (default 1)", set: "the set whose catalog to compare with (default: the PDF's folder)" },
  returns: "{pdf, page, paper, picture (look at it with view(picture)), views:[{n, boxMm, box_px, sizeMm, labels, scales, kind?}], cataloged:[names on this page]}",
  example: 'await scripts.run("views", { pdf: "plans/house.pdf", page: 2 })',
};

export default async function ({ drawings }, { pdf, page = 1, set } = {}) {
  if (!pdf) throw new Error("give the pdf (and page)");
  const r = await drawings.views(pdf, Number(page));
  let cataloged = [];
  try {
    const s = await drawings.sheets(set ?? pdf);
    cataloged = s.pages.find((p) => p.page === Number(page) && pdf.endsWith(p.pdf))?.views ?? [];
  } catch {}
  return { pdf: r.pdf, page: r.page, paper: r.paper, picture: r.picture, views: r.views.map(({ pieces, ...v }) => v), cataloged, note: r.note };
}
