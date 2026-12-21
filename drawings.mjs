// The drawings kit's one source, the `drawings` global: it runs drawings.py (PyMuPDF, in the kit's own .venv)
// and returns its JSON. Every position is read from the PDF's vectors, never from a picture.
//
// A target is a view of a drawing set, { set, view }, or a page of a PDF, { pdf, page }. Strings work too:
// "plans/house.pdf#2" is page 2, "plans#ground-floor" is a view of the set in plans/, and a bare name is a
// view of the set in the folder the agent works in. Relative paths count from that folder.
import { execFile } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const notInThisAsk = (what) =>
  new Error(`not in this ask: ${what} writes files, and the caller did not ask for a change (act: true), so nothing was written. Give the result as text, and say that writing it needs \`ask\` with act: true.`);

export function make({ settings = {}, kitDir, cwd, act = false }) {
  const python = path.join(kitDir, ".venv", "bin", "python");
  const script = path.join(kitDir, "drawings.py");
  // The investigator's REPL runs in a folder of its own; DRAWINGS_CWD is the caller's, found by `pwd` there.
  const here = settings.DRAWINGS_CWD || cwd || process.cwd();
  const state = process.env.ASK_KIT_STATE ? path.join(process.env.ASK_KIT_STATE, "drawings") : path.join(os.homedir(), ".local", "state", "ask-kit", "drawings");
  const abs = (p) => path.resolve(here, String(p).replace(/^~(?=$|\/)/, os.homedir()));
  const slug = (s) => String(s).replace(/\.pdf$/i, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase().slice(-60);
  const stamp = (...parts) => crypto.createHash("sha1").update(parts.join("|")).digest("hex").slice(0, 8);

  let ready = null;
  const ensure = () =>
    (ready ??= new Promise((resolve, reject) => {
      if (fs.existsSync(python)) return resolve();
      execFile("bash", [path.join(kitDir, "build.sh")], { cwd: kitDir, timeout: 600_000 }, (err, _out, errOut) => {
        if (!err) return resolve();
        ready = null;
        reject(new Error(`the kit's Python environment (.venv) is missing and building it failed: ${String(errOut || err.message).slice(-800)}. Run: bash ${path.join(kitDir, "build.sh")}`));
      });
    }));

  async function run(args, input) {
    await ensure();
    return new Promise((resolve, reject) => {
      const p = execFile(python, [script, ...args], { cwd: here, maxBuffer: 64 << 20, timeout: 240_000 }, (err, out, errOut) => {
        let j = null;
        try { j = JSON.parse(out); } catch {}
        if (j?.error) return reject(new Error(j.error));
        if (err || !j) return reject(new Error(String(errOut || err?.message || "drawings.py printed nothing").trim().split("\n").slice(-8).join("\n")));
        resolve(j);
      });
      if (input != null) p.stdin.end(input);
    });
  }

  function parse(target) {
    if (target && typeof target === "object") return { ...target };
    const s = String(target ?? "");
    let m = s.match(/^(.*\.pdf)(?:#(\d+))?$/i);
    if (m) return { pdf: m[1], page: m[2] ? Number(m[2]) : 1 };
    m = s.match(/^(.*)#([a-z0-9][a-z0-9-]*)$/);
    if (m) return { set: m[1], view: m[2] };
    if (/^[a-z0-9][a-z0-9-]*$/.test(s)) return { set: ".", view: s };
    throw new Error(`"${s}" is not a target: give { set, view } (a view of a cataloged set) or { pdf, page }, or "plan.pdf#2", or "set-folder#view-name"`);
  }

  function where(target, o = {}) {
    const t = parse(target);
    const args = [];
    if (t.view) args.push(abs(t.set ?? "."), "--view", t.view);
    else if (t.pdf) args.push(abs(t.pdf), "--page", String(t.page ?? 1));
    else throw new Error("name a view ({ set, view }) or a PDF page ({ pdf, page })");
    const scale = t.scale ?? o.scale;
    if (scale) args.push("--scale", String(scale).replace(/^1\s*:\s*/, ""));
    if (o.box) args.push("--box", Array.isArray(o.box) ? o.box.join(",") : String(o.box));
    return { args, t };
  }

  const cap = (res, key, limit = 150) => {
    if (Array.isArray(res?.[key]) && res[key].length > limit) {
      res.more = res[key].length - limit;
      res[key] = res[key].slice(0, limit);
      res.note = [res.note, `${res.more} more not shown: narrow it with a box or a pattern`].filter(Boolean).join(" ");
    }
    return res;
  };

  const drawings = {
    act,
    cwd: here,
    python,
    script,
    stateDir: state,

    sheets: (set = ".") => run(["sheets", abs(set)]),

    find: (set, pattern) => run(["find", abs(set ?? "."), String(pattern)]),

    catalog: (set = ".") => run(["catalog", abs(set)]),

    views: (pdf, page = 1, o = {}) => {
      const out = o.out ? abs(o.out) : path.join(state, `views-${slug(path.basename(String(pdf)))}-p${page}.png`);
      const args = ["views", abs(pdf), "--page", String(page), "--out", out];
      if (o.gap) args.push("--gap", String(o.gap));
      if (o.min) args.push("--min", String(o.min));
      return run(args);
    },

    render: (pdf, page = 1, o = {}) => {
      const out = o.out ? abs(o.out) : path.join(state, `sheet-${slug(path.basename(String(pdf)))}-p${page}-${o.dpi ?? 150}.png`);
      return run(["render", abs(pdf), "--page", String(page), "--out", out, ...(o.dpi ? ["--dpi", String(o.dpi)] : [])]);
    },

    text: async (target, o = {}) => {
      const { args } = where(target, o);
      if (o.pattern) args.push("--pattern", o.pattern instanceof RegExp ? o.pattern.source : String(o.pattern));
      return cap(await run(["text", ...args]), "rows", o.limit ?? 200);
    },

    lines: async (target, o = {}) => {
      const { args } = where(target, o);
      args.push("--dir", o.dir === "h" || o.dir === "across" ? "h" : "v");
      if (o.min != null) args.push("--min", String(o.min));
      if (o.layer) args.push("--layer", String(o.layer));
      if (o.penMin) args.push("--pen-min", String(o.penMin));
      return cap(await run(["lines", ...args]), "rows", o.limit ?? 150);
    },

    pens: (target, o = {}) => run(["pens", ...where(target, o).args]),

    crop: (target, o = {}) => {
      const { args, t } = where(target, o);
      const out = o.out ? abs(o.out) : path.join(state, `crop-${slug(t.view ?? `${path.basename(t.pdf)}-p${t.page ?? 1}`)}-${stamp(JSON.stringify(t), String(o.box ?? ""), String(o.dpi ?? ""))}.png`);
      return run(["crop", ...args, "--out", out, ...(o.dpi ? ["--dpi", String(o.dpi)] : [])]);
    },

    scale: (target, o = {}) => run(["scale", ...where(target, o).args]),

    stair: (target, o = {}) => {
      const { args } = where(target, o);
      if (o.min) args.push("--min", String(o.min));
      return run(["stair", ...args]);
    },

    registration: (target, points, o = {}) => run(["register", ...where(target, { ...o, box: undefined }).args, "--points", JSON.stringify(points)]),

    // Acting: these write into the drawing set's folder.
    register: (target, points, o = {}) => {
      if (!act) throw notInThisAsk("registering a view");
      return run(["register", ...where(target, { ...o, box: undefined }).args, "--points", JSON.stringify(points), "--write"]);
    },

    writeCatalog: (set, views, o = {}) => {
      if (!act) throw notInThisAsk("writing the catalog");
      return run(["catalog", abs(set ?? "."), "--write", "-", ...(o.title ? ["--title", o.title] : [])], JSON.stringify(views));
    },

    record: (file, rows) => {
      if (!act) throw notInThisAsk("recording readings");
      let f = abs(file ?? "reading.md");
      if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, "reading.md");
      const cell = (v) => String(v ?? "").replace(/\|/g, "\\|").replace(/\n/g, " ").trim();
      const lines = [].concat(rows).map((r) => (typeof r === "string" ? r.trim() : `| ${cell(r.what)} | ${cell(r.value)} | ${cell(r.sheet)} |`));
      const bad = lines.filter((l) => !/^\|.*\|$/.test(l));
      if (bad.length) throw new Error(`each row is { what, value, sheet } or a table line "| what | value | sheet |": ${bad[0]}`);
      let text = fs.existsSync(f) ? fs.readFileSync(f, "utf8") : "# What the drawings say\n\n| What | Value | Sheet |\n|---|---|---|\n";
      const all = text.split("\n");
      let last = -1;
      all.forEach((l, i) => { if (/^\|.*\|\s*$/.test(l)) last = i; });
      if (last < 0) {
        all.push("", "| What | Value | Sheet |", "|---|---|---|");
        last = all.length - 1;
      }
      all.splice(last + 1, 0, ...lines);
      text = all.join("\n");
      fs.mkdirSync(path.dirname(f), { recursive: true });
      fs.writeFileSync(f, text);
      return { wrote: f, added: lines.length };
    },
  };
  return drawings;
}
