export const meta = {
  purpose: "Where a word, label or figure is written on every sheet of a set, with each sheet's number, status, revision and date, in the order the rule puts them (highest status, then the later date). Use it to find every sheet that draws a thing, and to settle two sheets that disagree.",
  params: { set: "the folder of drawings or one PDF (default: the folder the agent works in)", pattern: "a regular expression, any case: 'stair|UP|DN', 'FFL|level', '^3600$'" },
  returns: "{pattern, sheets:[{sheet, pdf, page, status, revision, date, hits:[{text, view?, viewMm?, paperMm}]}], order}",
  example: 'await scripts.run("find", { set: "plans", pattern: "FFL|ceiling" })',
};

export default async function ({ drawings }, { set = ".", pattern } = {}) {
  if (!pattern) throw new Error("give a pattern: the word or figure to look for");
  const r = await drawings.find(set, pattern);
  return {
    pattern,
    sheets: r.sheets.map((s) => ({ sheet: s.number, pdf: s.pdf, page: s.page, status: s.status, revision: s.revision, date: s.date, hits: s.hits, ...(s.more ? { more: s.more } : {}) })),
    order: r.order,
  };
}
