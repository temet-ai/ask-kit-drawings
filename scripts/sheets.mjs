export const meta = {
  purpose: "A drawing set at a glance: every page of every PDF with its number, title, status, revision, date and scale from the title block, whether it is a CAD drawing or a scan, the cataloged views on it, and the order in which the sheets count (highest status, then the later date).",
  params: { set: "the folder of drawings, a panels.json, a floorplan house folder, or one PDF (default: the folder the agent works in)" },
  returns: "{set, catalog, counts:[{sheet, pdf, page, status, revision, date}] in the order they count, pages:[{pdf, page, number, title, status, revision, date, scales, paper, kind, views}], scans, rule}",
  example: 'await scripts.run("sheets", { set: "plans" })',
};

export default async function ({ drawings }, { set = "." } = {}) {
  const r = await drawings.sheets(set);
  const pages = r.pages.map((p) => ({
    pdf: p.pdf, page: p.page, number: p.number, title: p.titleLines.slice(0, 2).join(" / "), status: p.status,
    ...(p.otherStatuses.length ? { otherStatuses: p.otherStatuses } : {}),
    revision: p.revision, date: p.date, scales: [...new Set(p.scales.map((s) => (s.stated ? `1:${s.scale} (${s.stated})` : `1:${s.scale}`)))],
    paper: p.paper, kind: p.kind, views: p.views,
  }));
  const counts = [...r.pages].sort((a, b) => b.rank - a.rank || String(b.date ?? "").localeCompare(String(a.date ?? "")))
    .map((p) => ({ sheet: p.number, pdf: p.pdf, page: p.page, status: p.status, revision: p.revision, date: p.date }));
  return { set: r.set, catalog: r.catalog, views: r.views, counts, pages, scans: pages.filter((p) => !p.kind.startsWith("vector")).map((p) => `${p.pdf} p${p.page}`), rule: r.rule };
}
