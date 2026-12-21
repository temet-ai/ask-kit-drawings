export const meta = {
  purpose: "A flight of stairs on a plan: the step lines (count, spacing = the going, where the flight starts and ends, its width), the words near it (UP, DN, 12 x 217, R=, G=, levels), and a crop with a ruler to look at.",
  params: { set: "the drawing set (with view)", view: "the view's name", pdf: "or a PDF (with page)", page: "the page, from 1", box: "[x0, y0, x1, y1] real mm around one flight (default the whole view)" },
  returns: "{scale, runs:[{lines, spacing, first, last, flightLong, width, widthFrom, widthTo}], words, crop (look at it with view(crop)), rule}",
  example: 'await scripts.run("stair", { set: "plans", view: "ground-floor", box: [4500, 7000, 8000, 9000] })',
};

export default async function ({ drawings }, { set, view, pdf, page, box, scale } = {}) {
  const target = view ? { set: set ?? ".", view, scale } : { pdf, page: Number(page ?? 1), scale };
  const s = await drawings.stair(target, { box });
  let crop = null;
  try { crop = (await drawings.crop(target, { box })).wrote; } catch {}
  return { scale: s.scale, scaleFrom: s.scaleFrom, origin: s.origin, runs: s.runs.slice(0, 4), words: s.words, crop, rule: s.rule };
}
