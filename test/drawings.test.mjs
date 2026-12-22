// The kit's module and scripts on the bench fixtures, with no model: node test/drawings.test.mjs
// Needs the kit's .venv (bash build.sh). Writes only into a temporary folder.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { make } from "../drawings.mjs";

const kitDir = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "drawings-test-"));
process.env.ASK_KIT_STATE = tmp;
const drawings = make({ kitDir, cwd: kitDir, act: false });
const run = async (name, params) => (await import(path.join(kitDir, "scripts", `${name}.mjs`))).default({ drawings }, params);
const W = "bench/fixtures/weatherwax";
const shed = "bench/fixtures/ogg-shed";

const sheets = await run("sheets", { set: W });
assert.deepEqual(sheets.pages.map((p) => p.number), ["W-01", "W-02", "W-03"]);
assert.equal(sheets.pages[2].scales[0], "1:100");
assert.deepEqual(sheets.pages[1].views, ["loft", "section-a-a"]);

const shedSheets = await run("sheets", { set: shed });
const counts = shedSheets.counts;
assert.deepEqual(counts.map((c) => `${c.sheet} ${c.revision} ${c.status}`), ["S-01 C CONSTRUCTION", "S-01 A TENDER", "E-01 A INFORMATION"]);

// A CAD sheet with few lines is not a scan; a page that is only a picture is.
assert.equal(shedSheets.pages.find((p) => p.number === "E-01").kind, "vector, few lines");
assert.deepEqual(shedSheets.scans, []);
const scan = path.join(tmp, "scan.pdf");
execFileSync(drawings.python, ["-c", `import pymupdf, sys
d = pymupdf.open(); p = d.new_page()
x = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40)); x.clear_with(200)
p.insert_image(p.rect, pixmap=x); d.save(sys.argv[1])`, scan]);
assert.deepEqual((await run("sheets", { set: scan })).scans, ["scan.pdf p1"]);

const found = await run("find", { set: shed, pattern: "^(3000|3600)$" });
assert.equal(found.sheets[0].hits[0].text, "3600");

const door = await run("measure", { set: W, view: "ground-floor", box: [1400, 1400, 13000, 1800] });
assert.ok(door.up.some((r) => r.x === 6102) && door.up.some((r) => r.x === 7102), "front door jambs at 6102 and 7102 from the view's corner");

const stair = await run("stair", { set: W, view: "ground-floor", box: [4800, 7300, 7500, 8600] });
assert.equal(stair.runs[0].lines, 12);
assert.equal(stair.runs[0].spacing, 170);
assert.ok(fs.existsSync(stair.crop));

const scale = await run("scale", { set: W, view: "site" });
assert.match(scale.verdict, /1:100.*agrees/);

const views = await run("views", { pdf: `${W}/weatherwax-cottage.pdf`, page: 2 });
assert.deepEqual(views.views.map((v) => v.labels[0]), ["LOFT", "SECTION A-A", "LOFT, AND SECTION A-A"]);
assert.ok(fs.existsSync(views.picture));

const reg = await drawings.registration({ set: W, view: "ground-floor" }, [{ sheet: [1502, 1501], model: [0, 7.2] }, { sheet: [12302, 8701], model: [10.8, 0] }]);
assert.deepEqual(reg.corner, [-1.502, 8.701]);
assert.deepEqual(reg.checks[0].offMm, [0, 0]);

assert.throws(() => drawings.record(path.join(tmp, "reading.md"), [{ what: "a", value: "b", sheet: "c" }]), /not in this ask/);

// Acting, on a copy of the shed set.
const copy = path.join(tmp, "shed");
fs.cpSync(path.join(kitDir, shed), copy, { recursive: true });
const acting = make({ kitDir, cwd: kitDir, act: true });
const found2 = await acting.views(path.join(copy, "ogg-shed-S-01-revC.pdf"), 1);
const [plan, elevation] = found2.views;
const wrote = await acting.writeCatalog(copy, [
  { name: "shed-plan", title: "Plan, S-01 Rev C", group: "plans", pdf: "ogg-shed-S-01-revC.pdf", page: 1, box_mm: plan.boxMm, status: "CONSTRUCTION", sheet: "S-01", revision: "C", date: "2026-04-14", scale: 25 },
  { name: "shed-front", title: "Front elevation, S-01 Rev C", group: "elevations", pdf: "ogg-shed-S-01-revC.pdf", page: 1, box_mm: elevation.boxMm, status: "CONSTRUCTION", sheet: "S-01", revision: "C", scale: 25 },
]);
assert.equal(wrote.views, 2);
assert.ok(fs.existsSync(path.join(copy, "panels", "plans", "shed-plan.png")) && fs.existsSync(wrote.index));
const walls = await acting.lines({ set: copy, view: "shed-plan" }, { dir: "v", penMin: 0.8, min: 50 });
const xs = walls.rows.map((r) => r.x);
assert.equal(Math.round(xs.at(-1) - xs[0]), 3600, "the shed is 3600 long between its outer faces");
const r = await acting.register({ set: copy, view: "shed-plan" }, [{ sheet: [xs[0], walls.rows[0].yFrom], model: [0, 2.4] }]);
assert.match(r.wrote, /panels\.json/);
assert.ok((await acting.catalog(copy)).views.find((v) => v.name === "shed-plan").registered);
const rec = acting.record(copy, [{ what: "Shed length", value: "3600", sheet: "S-01 Rev C, CONSTRUCTION" }]);
assert.match(fs.readFileSync(rec.wrote, "utf8"), /\| Shed length \| 3600 \| S-01 Rev C, CONSTRUCTION \|/);

fs.rmSync(tmp, { recursive: true, force: true });
console.log("drawings: all checks pass");
