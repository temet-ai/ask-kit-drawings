// A target is what a call reads:
//   { set, view }    a view of a drawing set: set is its folder (panels.json there or in plans/ below it, or a floorplan
//                    house folder), view a name from its catalog. "plans#ground-floor" says the same; a bare "ground-floor"
//                    is a view of the set in the folder the agent works in.
//   { pdf, page }    a page of a PDF, uncataloged. "plans/house.pdf#2" says the same. page counts from 1.
// Either may carry scale (50 or "1:50") to override the scale the kit finds.
// Imperial sheets work too: 1/4" = 1'-0" is read as 1:48, and 12'-9 3/4" as a written dimension in mm.
// Positions are real millimetres from the view's top left corner (the page's, with no view), x right, y down.
// box is [x0, y0, x1, y1] in those millimetres. A registered view also gives model metres:
// x = corner x + X / 1000, y = corner y - Y / 1000.
type Target = { set?: string; view?: string; pdf?: string; page?: number; scale?: number | string } | string;
type Box = [number, number, number, number] | string;

interface Head {
  pdf: string; page: number; view?: string; superseded_by?: string;
  scale: string | null;   // "1:50"
  scaleFrom: string;      // where the scale came from: given, registered, the catalog's entry, written on the view or sheet, the title block
  origin: string;
  registered?: { corner: [number, number]; kept: string; model: string };
}

interface TitleBlock {
  number: string | null; status: "CONSTRUCTION" | "TENDER" | "COUNCIL" | "INFORMATION" | null;
  rank: number;           // 4 CONSTRUCTION, 3 TENDER, 2 COUNCIL, 1 INFORMATION, 0 none found
  statusLine: string | null; otherStatuses: string[]; revision: string | null;
  date: string | null;    // ISO, read day-first unless that cannot be; dateWritten is the text as written
  dateWritten: string | null;
  scales: { scale: number; line: string; stated?: string }[];  // "1:50 @ A1" on an A3 page comes back as 100, with stated
  notToScale: boolean; titleLines: string[];
  blockBoxMm: [number, number, number, number] | null;        // the title block, paper mm from the page's top left: crop it to look
}

declare const drawings: {
  act: boolean;          // true when this ask may write (catalog, register, record)
  cwd: string;           // the caller's folder: relative paths count from it
  python: string;        // the kit's own Python, with PyMuPDF (import pymupdf): sh(`${drawings.python} -c "..."`) for anything not here
  script: string;        // drawings.py, which every call runs; `${drawings.python} ${drawings.script} --help` lists its commands
  stateDir: string;      // where crops and sheet pictures go unless out is given

  // Every page of every PDF in a set (or one PDF): paper size, how many lines, the title block, and the cataloged
  // views on it. kind: "vector"; "vector, few lines", a text page or a small drawing, not a scan; or "a picture
  // only: ...", a scan: ask for the CAD export. rule: which drawing counts.
  sheets(set?: string): Promise<{ set: string; catalog: string | null; views: number; rule: string;
    pages: ({ pdf: string; page: number; paper: string; rotation: number; lines: number; texts: number; kind: string; views: string[] } & TitleBlock)[] }>;

  // Where a word or figure is written on every sheet of a set: a regex, any case. Sheets come in the order the rule puts
  // them (highest status, then the later date), each with its number, status, revision and date.
  find(set: string, pattern: string): Promise<{ sheets: { pdf: string; page: number; number: string | null; status: string | null;
    rank: number; revision: string | null; date: string | null;
    hits: { text: string; paperMm: [number, number]; view?: string; viewMm?: [number, number] }[]; more: number }[] }>;

  // The set's catalog (panels.json): each view with its PDF, page, scale and registration.
  catalog(set?: string): Promise<{ catalog: string | null; views: { name: string; title?: string; group?: string; pdf: string; page: number;
    status?: string; scale?: number; registered?: [number, number]; superseded_by?: string }[]; index: string | null }>;

  // The views on a page, found from its lines, with their labels and scales, and a picture of the page with each box
  // drawn and numbered (picture): look at it with view(picture) before naming them.
  views(pdf: string, page?: number, o?: { out?: string; gap?: number; min?: number }): Promise<{ paper: string; picture: string;
    views: { n: number; boxMm: [number, number, number, number]; box_px: [number, number, number, number]; sizeMm: [number, number];
      pieces: number; labels: string[]; scales: string[]; kind?: string }[] }>;

  // A page as a picture (150 dpi unless dpi), for looking only.
  render(pdf: string, page?: number, o?: { dpi?: number; out?: string }): Promise<{ wrote: string; dpi: number; px: [number, number] }>;

  // Each line of text: centre x, y, whether it reads up the sheet, font size, model position when registered.
  text(target: Target, o?: { pattern?: string | RegExp; box?: Box; scale?: number; limit?: number }): Promise<Head & {
    count: number; rows: { x: number; y: number; text: string; up: boolean; size: number; model?: [number, number] }[] }>;

  // The lines that run one way: dir "v" (up the sheet: x constant) or "h" (across: y constant), with the pieces of one
  // line joined, dashes too. Each row: where it is, the step from the row before, where it runs, its length, pen width,
  // colour and CAD layer when not plain, dashed. min: shortest real mm to list (300). penMin: only pens this wide or wider.
  lines(target: Target, o?: { dir?: "v" | "h"; box?: Box; min?: number; layer?: string; penMin?: number; scale?: number; limit?: number }):
    Promise<Head & { count: number; rows: Record<string, number | string | boolean>[]; note: string }>;

  // Pen widths, colours and layers in a view or box, with how much each draws: tells walls from dimension lines.
  pens(target: Target, o?: { box?: Box }): Promise<Head & { pens: { pen: number; colour?: string; layer?: string; pieces: number; paperMm: number; realMm?: number; dashed: number; curves: number }[] }>;

  // A sharp picture of a view or a box with a red ruler in real mm along the top and left: look at it with view(wrote).
  crop(target: Target, o?: { box?: Box; out?: string; dpi?: number }): Promise<Head & { wrote: string; dpi: number; px: [number, number]; ruler: string; boxMm: number[] | null }>;

  // The scale written on the view or sheet, checked: each written figure against the line it sits on.
  scale(target: Target): Promise<Head & { written: string[]; writtenWhere: string; figures: number; byScale: Record<string, number>;
    agreeAt?: string; agreeing?: number;  // the ratio most figures agree on: off every standard scale, the sheet is printed at another size
    verdict: string; disagree: { figure: string; at: [number, number]; fitsScales: string[] | string }[] }>;

  // Runs of evenly spaced parallel lines of one length in a box (the step lines of a flight), with stair words near it
  // (UP, DN, 12 x 217, R=, G=, levels). Give a box around one flight.
  stair(target: Target, o?: { box?: Box; min?: number }): Promise<Head & {
    runs: { lines: number; spacing: number; runs: string; first: number; last: number; flightLong: number; width: number; widthFrom: number; widthTo: number; pen: number }[];
    words: { x: number; y: number; text: string }[]; rule: string }>;

  // Where a view's top left corner lies in a model, from points read on the sheet ([X, Y] real mm) and where each lies
  // in the model ([x, y] metres, y up). The first point sets the corner; every other point checks it (offMm), and
  // lengthRatio shows whether the scale holds. Writes nothing.
  registration(target: Target, points: { sheet: [number, number]; model: [number, number] }[]): Promise<Head & {
    corner: [number, number]; scale: number; checks: { sheet: number[]; model: number[]; registered: number[]; offMm: [number, number] }[];
    lengthRatio?: number; warning?: string }>;

  // Acting (needs act): each writes into the drawing set's folder.
  // registration, then writes the corner and scale: into a floorplan home.toml's [plans.sheets.NAME] when the set is a
  // floorplan house, else into the view's entry in panels.json.
  register(target: Target, points: { sheet: [number, number]; model: [number, number] }[]): Promise<{ corner: [number, number]; wrote: string }>;
  // Adds or changes views in panels.json (by name; { name, remove: true } drops one), then writes the sheet pictures
  // (sheets/), one picture per view (panels/<group>/<name>.png) and index.html to browse them. A view:
  // { name: "ground-floor", title, group, pdf (path from the set folder), page, box_mm [left, top, right, bottom] paper mm
  //   or box_px [left, top, width, height] at 150 dpi, status, sheet, revision, date, scale, superseded_by }
  writeCatalog(set: string, views: object[], o?: { title?: string }): Promise<{ wrote: string; views: number; shown: number; pictures: number; index: string }>;
  // Adds rows to a readings table (reading.md: | What | Value | Sheet |), after its last row; makes the file when missing.
  // file may be a folder (its reading.md).
  record(file: string, rows: ({ what: string; value: string; sheet: string } | string)[]): { wrote: string; added: number };
};
