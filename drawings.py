#!/usr/bin/env python3
"""Reads architects' and engineers' CAD drawings from the PDF itself. Every line and every written figure is a vector
there, at an exact place, so nothing is measured off a picture. The ask-kit drawings kit runs this file; it also runs
by hand, and every command prints JSON:

    python drawings.py sheets SET                                   # every page of every PDF: paper, lines, title block
    python drawings.py views  PLAN.pdf --page 2 --out p2.png        # the views on a sheet, found from its lines
    python drawings.py text   SET --view ground-floor --pattern '^\\d{3,5}$'
    python drawings.py lines  SET --view ground-floor --box 0,0,6000,4000 --dir v --min 600
    python drawings.py crop   PLAN.pdf --page 1 --scale 50 --box 0,0,6000,4000 --out crop.png
    python drawings.py scale  SET --view site                       # the scale written, checked against the lines
    python drawings.py stair  SET --view ground-floor --box 3500,5900,6000,7100
    python drawings.py find   SET 'FFL|level'                       # a word on every sheet, ranked by which counts
    python drawings.py catalog SET [--write views.json]             # the views of the set (panels.json), or write them
    python drawings.py register SET --view ground-floor --points '[{"sheet":[1502,1501],"model":[0,7.2]}]' [--write]
    python drawings.py render PLAN.pdf --page 1 --out sheet.png

SET is a folder of drawings: its catalog is panels.json in it or in plans/ below it, or the [plans] folder of a
floorplan home.toml there. Positions are real millimetres from the view's top left corner (the page's, with no view),
x to the right and y down. A registered view also gives model metres: x = corner x + X / 1000, y = corner y - Y / 1000.
"""
import argparse, datetime, html, json, math, os, re, sys, tomllib
import pymupdf

PT = 25.4 / 72                                   # a PDF point in millimetres of paper
DPI = 150                                        # the catalog's sheet pictures; box_px counts in these pixels
STATUS = [                                       # which drawing counts: the highest status, then the later date
    ("CONSTRUCTION", 4, r"\bconstruction\b"),
    ("TENDER", 3, r"\btender\b"),
    ("COUNCIL", 2, r"\b(council|planning|municipal|statutory|building (regulations?|control|consent|plans?)|submission)\b"),
    ("INFORMATION", 1, r"\b(information|preliminary|sketch|concept|draft)\b"),
]
NOT_STATUS = r"\bnot\s+(for|to be used for)\s+construction\b"
VIEW_WORDS = (r"\b(plans?|floor|ground|first|second|loft|roof|basement|site|sections?|elevations?|details?|schedules?|layout|"
              r"setting out|foundations?|electrical|plumbing|drainage|garden|landscap\w*|views?|axonometric|isometric|perspective)\b")
FIGURE = r"^\d{1,3}(?:[ ,\u2009]\d{3})+$|^\d{2,6}$"
STANDARD = [1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 200, 250, 500, 1000, 1250, 2000, 2500, 5000]
A_SIZES = {f"A{i}": (w, h) for i, (w, h) in enumerate([(841, 1189), (594, 841), (420, 594), (297, 420), (210, 297), (148, 210)])}
US_SIZES = {"Letter": (216, 279), "Legal": (216, 356), "Tabloid": (279, 432), "ANSI C": (432, 559), "ANSI D": (559, 864), "ANSI E": (864, 1118),
            "ARCH A": (229, 305), "ARCH B": (305, 457), "ARCH C": (457, 610), "ARCH D": (610, 914), "ARCH E": (914, 1219)}
IMPERIAL = [4, 8, 12, 16, 24, 32, 48, 64, 96, 120, 192, 240, 360, 480, 600, 720, 1200]     # 3" = 1'-0" ... 1" = 100'
STANDARD = sorted(set(STANDARD + IMPERIAL))
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "sheets", "panels"}


def fail(msg):
    print(json.dumps({"error": msg}))
    sys.exit(2)


def out(obj):
    print(json.dumps(obj, ensure_ascii=False))


def slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"\.pdf$", "", name, flags=re.I)).strip("-").lower()


def hexcol(c):
    return "" if not c else "#" + "".join(f"{round(v * 255):02x}" for v in c[:3])


def paper(rect):
    w, h = rect.width * PT, rect.height * PT
    lo, hi = sorted((w, h))
    for name, (a, b) in {**A_SIZES, **US_SIZES}.items():
        if abs(lo - a) / a < .02 and abs(hi - b) / b < .02:
            return f"{name} {'landscape' if w > h else 'portrait'}"
    return f"{w:.0f} x {h:.0f} mm"


# ---- one page ----------------------------------------------------------------------------------------------------

class Sheet:
    """A page as it is shown: positions in points from its top left, with the page's rotation applied."""

    def __init__(self, pdf, n):
        if not os.path.isfile(pdf):
            fail(f"no such PDF: {pdf}")
        self.pdf, self.n = pdf, n
        self.doc = pymupdf.open(pdf)
        if not 1 <= n <= len(self.doc):
            fail(f"{os.path.basename(pdf)} has {len(self.doc)} pages, not a page {n}")
        self.page = self.doc[n - 1]
        self.m = self.page.rotation_matrix
        self.rect = self.page.rect
        self._lines = self._segs = None

    def pt(self, x, y):
        m = self.m
        return x * m.a + y * m.c + m.e, x * m.b + y * m.d + m.f

    def text_lines(self):
        """Each line of text: its box, its words, whether it reads up the sheet, its font size."""
        if self._lines is None:
            L = []
            for b in self.page.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    t = "".join(s["text"] for s in l["spans"]).strip()
                    if not t:
                        continue
                    r = pymupdf.Rect(l["bbox"]) * self.m
                    dx, dy = l["dir"]
                    up = abs(dx * self.m.b + dy * self.m.d) > .7
                    L.append({"r": r, "text": t, "up": up, "size": round(max((s["size"] for s in l["spans"]), default=0), 1)})
            self._lines = L
        return self._lines

    def segments(self):
        """Every straight piece the PDF draws: (a, b, pen, colour, dashed, layer, curve)."""
        if self._segs is None:
            S = []
            for g in self.page.get_cdrawings():
                stroked = "s" in (g.get("type") or "s")
                w = (g.get("width") or 0.0) if stroked else 0.0
                col = hexcol(g.get("color") if stroked else g.get("fill"))
                dashed = re.sub(r"\s", "", g.get("dashes") or "[]0") not in ("[]0", "")
                layer = g.get("layer") or ""
                for it in g["items"]:
                    k = it[0]
                    if k == "l":
                        pts = [(it[1], it[2])]
                    elif k == "re":
                        x0, y0, x1, y1 = it[1]
                        pts = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
                    elif k == "qu":
                        ul, ur, ll, lr = it[1]
                        pts = [(ul, ur), (ur, lr), (lr, ll), (ll, ul)]
                    elif k == "c":
                        pts = [(it[1], it[4])]
                    else:
                        continue
                    for a, b in pts:
                        S.append((self.pt(*a), self.pt(*b), round(w, 2), col, dashed, layer, k == "c"))
            self._segs = S
        return self._segs

    def lines_in(self, area):
        return [l for l in self.text_lines() if area.contains(pymupdf.Point((l["r"].x0 + l["r"].x1) / 2, (l["r"].y0 + l["r"].y1) / 2))]


def inside(a, b, area):
    """Whether a straight piece touches the area. A straight line's box has no width, so Rect.intersects drops it."""
    return not (max(a[0], b[0]) < area.x0 or min(a[0], b[0]) > area.x1 or max(a[1], b[1]) < area.y0 or min(a[1], b[1]) > area.y1)


# ---- what a sheet says about itself ------------------------------------------------------------------------------

def iso(y, mo, d):
    try:
        return datetime.date(y if y > 99 else 2000 + y, mo, d).isoformat()
    except ValueError:
        return None


def dates_in(t, month_first=False):
    found = []
    for m in re.finditer(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", t):
        found.append((m.group(0), iso(int(m[1]), int(m[2]), int(m[3]))))
    for m in re.finditer(r"(?<![\d/.-])(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?![\d/.-])", t):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        first, second = (b, a) if month_first else (a, b)                   # day first, month first on US paper, unless that cannot be
        found.append((m.group(0), iso(y, second, first) if second <= 12 else iso(y, first, second)))
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?[ .-]+([A-Za-z]{3,9})\.?[ .,-]+(\d{4})\b", t):
        mo = MONTHS.get(m[2][:3].lower())
        if mo:
            found.append((m.group(0), iso(int(m[3]), mo, int(m[1]))))
    for m in re.finditer(r"\b([A-Za-z]{3,9})\.?[ ]+(\d{1,2}),?[ ]+(\d{4})\b", t):
        mo = MONTHS.get(m[1][:3].lower())
        if mo:
            found.append((m.group(0), iso(int(m[3]), mo, int(m[2]))))
    return [(raw, d) for raw, d in found if d]


def inches(t):
    """3, 1/4, 1 1/2 as inches."""
    t = t.strip()
    m = re.fullmatch(r"(\d+)(?:\s+(\d+)\s*/\s*(\d+))?|(\d+)\s*/\s*(\d+)", t)
    if not m:
        return None
    if m[4]:
        return int(m[4]) / int(m[5])
    return int(m[1]) + (int(m[2]) / int(m[3]) if m[2] else 0)


def scales_in(t):
    """Scales in a line of text: 1:N, with the paper size when it says one (1:50 @ A1), and imperial ones
    (1/4" = 1'-0" is 1:48, 1" = 20' is 1:240). A time such as 1:49:07 is not a scale."""
    found = [(int(m[1]), m[2]) for m in re.finditer(r"(?<![\d.:])1\s*:\s*(\d{1,5})(?![\d.]|\s*:\s*\d)(?:\s*@\s*(A[0-5]))?", t, re.I)]
    for m in re.finditer(r"(\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|\d+)\s*(?:\"|''|in\b)\s*=\s*(\d+)\s*(?:'|ft\b)(?:\s*-?\s*(\d+)\s*(?:\"|''))?", t, re.I):
        a = inches(m[1])
        if a:
            k = (int(m[2]) * 12 + int(m[3] or 0)) / a
            found.append((int(k) if k == int(k) else round(k, 2), None))
    return found


def figure_mm(t):
    """A written dimension in mm: 3600, 16 225, 12'-9 3/4", 8 15/16". None for anything else."""
    t = t.strip().replace("\u2019", "'").replace("\u201d", '"').replace("''", '"')
    if re.fullmatch(FIGURE, t):
        return int(re.sub(r"\D", "", t))
    m = re.fullmatch(r"(\d+)\s*'\s*(?:-?\s*([\d\s/]+?)\s*\"?)?", t)
    if m:
        i = inches(m[2]) if m[2] and m[2].strip() else 0
        return None if i is None else round((int(m[1]) * 12 + i) * 25.4, 1)
    m = re.fullmatch(r"([\d\s/]+?)\s*\"", t)
    if m and inches(m[1]):
        return round(inches(m[1]) * 25.4, 1)
    return None


def at_paper(sh, k, size):
    """The scale on this paper of a scale stated at another paper size: 1:50 @ A1 printed on A3 is 1:100."""
    if not size or size.upper() not in A_SIZES:
        return k
    stated = A_SIZES[size.upper()][1]
    here = max(sh.rect.width, sh.rect.height) * PT
    v = round(k * stated / here, 2)
    return int(v) if v == int(v) else v


def title_block(sh):
    """What the title block says: number, status, revision, date, scales, title. Each found by its words, so each
    comes with the line it was read from; a crop of `box` shows the block itself."""
    W, H = sh.rect.width, sh.rect.height
    L = sh.text_lines()
    block = [l for l in L if (l["r"].x0 + l["r"].x1) / 2 > W * .72 or (l["r"].y0 + l["r"].y1) / 2 > H * .82]
    pool = block or L
    statuses = []
    sizes = sorted({l["size"] for l in pool}, reverse=True)
    title_size = sizes[1] if len(sizes) > 2 else float("inf")                 # the sheet's title, in the biggest fonts, is no status
    for l in pool:
        if re.search(NOT_STATUS, l["text"], re.I):
            continue
        labelled = re.search(r"\b(status|issued?|purpose|stage)\b", l["text"], re.I)
        if not labelled and l["size"] >= title_size:
            continue
        rest = l["text"]
        for _, _, rx in STATUS:
            rest = re.sub(rx, " ", rest, flags=re.I)
        rest = re.sub(r"\b(for|issued?|set|drawings?|documents?|only|stage|status|purpose|rev\w*|[A-Z]?\d+[./-]\d+[./-]\d+|[A-Z]\d?)\b|[\W_]", " ", rest, flags=re.I)
        if not labelled and (rest.strip() or len(l["text"]) > 40):
            continue
        for name, rank, rx in STATUS:
            if re.search(rx, l["text"], re.I):
                in_title = any(q is not l and q["size"] == l["size"] and re.search(rx, q["text"], re.I) and len(q["text"]) > len(l["text"]) + 3 for q in pool)
                if labelled or not in_title:                                     # "CONSTRUCTION" left over from a title such as CONSTRUCTION ASSEMBLIES
                    statuses.append({"status": name, "rank": rank, "line": l["text"]})
                break
    labelled = [s for s in statuses if re.search(r"\b(status|issue|purpose|stage)\b", s["line"], re.I)]
    status = max(labelled or statuses, key=lambda s: s["rank"], default=None)
    stamp = next((l["text"] for l in L if re.search(NOT_STATUS, l["text"], re.I)), None)
    if stamp:                                                                   # a sheet stamped not for construction is for information
        status = {"status": "INFORMATION", "rank": 1, "line": stamp}
        statuses.append(status)
    numbers = []
    for i, l in enumerate(pool):
        for m in re.finditer(r"\b([A-Z]{1,4}[-_.]?\d{1,4}(?:[-_.]\d{1,4})?[A-Z]?)\b", l["text"]):
            if re.match(r"^(A[0-5]|NTS)$", m[1]):
                continue
            label = re.search(r"\b(drawing|dwg|sheet)\b", l["text"], re.I) is not None
            numbers.append({"number": m[1], "line": l["text"], "labelled": label, "size": l["size"]})
    number = max(numbers, key=lambda n: (n["labelled"], n["size"]), default=None)
    revs = [{"revision": m[1], "line": l["text"]} for l in pool for m in re.finditer(r"\brev(?:ision)?\.?\s*[:#]?\s*([A-Z]{1,2}\d{0,2}|\d{1,2})\b", l["text"], re.I)]
    us = paper(sh.rect).split(" ")[0] in ("Letter", "Legal", "Tabloid", "ANSI", "ARCH")
    dates = sorted({(d, raw, l["text"]) for l in pool for raw, d in dates_in(l["text"], month_first=us)}, reverse=True)
    scales = []
    for l in L:
        for k, size in scales_in(l["text"]):
            near_word = re.search(r"\bscale", l["text"], re.I) or any(
                re.search(r"\bscale", q["text"], re.I) and abs(q["r"].x0 - l["r"].x0) < 90 and abs(q["r"].y0 - l["r"].y0) < 40 for q in L)
            if near_word or size or re.search(VIEW_WORDS, l["text"], re.I):
                scales.append({"scale": at_paper(sh, k, size), "line": l["text"], **({"stated": f"1:{k} @ {size.upper()}"} if size and at_paper(sh, k, size) != k else {})})
    nts = any(re.search(r"\b(nts|not to scale)\b", l["text"], re.I) for l in L)
    titled = sorted((l for l in pool if len(l["text"]) > 3 and not re.fullmatch(r"[\W\d]+", l["text"])), key=lambda l: -l["size"])
    box = None
    if block:
        box = pymupdf.Rect(min(l["r"].x0 for l in block), min(l["r"].y0 for l in block), max(l["r"].x1 for l in block), max(l["r"].y1 for l in block))
    return {
        "number": number["number"] if number else None,
        "status": status["status"] if status else None,
        "rank": status["rank"] if status else 0,
        "statusLine": status["line"] if status else None,
        "otherStatuses": sorted({s["status"] for s in statuses} - ({status["status"]} if status else set())),
        "revision": revs[-1]["revision"] if revs else None,
        "date": dates[0][0] if dates else None,
        "dateWritten": dates[0][1] if dates else None,
        "dateRead": "month first (US paper)" if us else "day first",
        "scales": scales[:8],
        "notToScale": nts,
        "titleLines": [l["text"] for l in titled[:4]],
        "blockBoxMm": [round(v * PT) for v in box] if box else None,
    }


def stated_scales(sh, area):
    """The scales written on a view (its label), else the title block's."""
    here = [(at_paper(sh, k, s), l["text"]) for l in sh.lines_in(area) for k, s in scales_in(l["text"])
            if re.search(r"\bscale|" + VIEW_WORDS, l["text"], re.I) or s]
    if here:
        return sorted({k for k, _ in here}), "written on the view" if area != sh.rect else "written on the sheet"
    tb = title_block(sh)
    return sorted({s["scale"] for s in tb["scales"]}), "from the title block"


# ---- a drawing set and its catalog -------------------------------------------------------------------------------

class Catalog:
    """A drawing set: its folder of PDFs, its panels.json (the views), and a floorplan home.toml when there is one."""

    def __init__(self, path):
        p = os.path.abspath(os.path.expanduser(path))
        self.home = None
        if os.path.isfile(p) and p.lower().endswith(".pdf"):
            p = os.path.dirname(p)
        if os.path.isfile(p) and p.endswith(".json"):
            self.file, self.folder = p, os.path.dirname(p)
        else:
            folder = p if os.path.isdir(p) else os.path.dirname(p)
            if not os.path.isdir(folder):
                fail(f"no such folder: {path}")
            plans = None
            for h in (os.path.join(folder, "home.toml"), os.path.join(os.path.dirname(folder), "home.toml")):
                if os.path.isfile(h):
                    with open(h, "rb") as f:
                        t = tomllib.load(f)
                    if "plans" in t and "folder" in t["plans"]:
                        hf = os.path.normpath(os.path.join(os.path.dirname(h), os.path.expanduser(t["plans"]["folder"])))
                        if h.startswith(folder + os.sep) or hf == folder:
                            self.home, plans = (h, t), hf
                            break
            if plans:
                self.folder = plans
            elif os.path.isfile(os.path.join(folder, "panels.json")) or not os.path.isfile(os.path.join(folder, "plans", "panels.json")):
                self.folder = folder
            else:
                self.folder = os.path.join(folder, "plans")
            self.file = os.path.join(self.folder, "panels.json")
        self.pdfroot = self.folder
        if self.home and "pdfs" in self.home[1]["plans"]:
            self.pdfroot = os.path.normpath(os.path.join(os.path.dirname(self.home[0]), os.path.expanduser(self.home[1]["plans"]["pdfs"])))
        self.views = json.load(open(self.file)) if os.path.isfile(self.file) else []

    def pdfs(self):
        found = []
        for where, dirs, files in os.walk(self.pdfroot):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            found += [os.path.join(where, f) for f in sorted(files) if f.lower().endswith(".pdf")]
        return found

    def entry(self, name):
        e = next((v for v in self.views if v["name"] == name), None)
        if not e:
            names = ", ".join(v["name"] for v in self.views if not v.get("superseded_by"))
            fail(f'no view "{name}" in {self.file}' + (f". There are: {names[:1500]}" if names else ": it has no views. Catalog the set first, or name a PDF and page."))
        return e

    def pdf_of(self, e):
        if e.get("pdf"):
            return os.path.normpath(os.path.join(self.folder, os.path.expanduser(e["pdf"]))), int(e.get("page", 1))
        m = re.match(r"(.*)_p(\d+)\.png$", os.path.basename(e.get("source", "")))
        if not m:
            fail(f'view "{e["name"]}" names neither a pdf and page nor a source like sheets/name_p1.png')
        hits = [p for p in self.pdfs() if slug(os.path.basename(p)) == m[1]]
        if not hits:
            fail(f'no PDF for {e["source"]} under {self.pdfroot}')
        return hits[0], int(m[2])

    @staticmethod
    def area(e, sh):
        if e.get("box_mm"):
            x0, y0, x1, y1 = (v / PT for v in e["box_mm"])
            return pymupdf.Rect(x0, y0, x1, y1)
        x, y, w, h = (v * 72 / DPI for v in e["box_px"])
        return pymupdf.Rect(x, y, x + w, y + h)

    def registration(self, name):
        """(corner, scale, where it is kept) for a view, from home.toml's [plans.sheets.NAME] or the view's own entry."""
        if self.home:
            q = self.home[1]["plans"].get("sheets", {}).get(name)
            if q and "corner" in q:
                return tuple(q["corner"]), q.get("scale"), os.path.basename(self.home[0])
        e = next((v for v in self.views if v["name"] == name), {})
        if "corner" in e:
            return tuple(e["corner"]), e.get("scale"), os.path.basename(self.file)
        return None, None, None


def own_scale(e):
    if isinstance(e.get("scale"), (int, float)):
        return e["scale"]
    for f in ("scale", "status", "title"):
        m = re.search(r"(?<![\d.])1\s*:\s*(\d{1,5})(?![\d.])", str(e.get(f, "")))
        if m:
            return int(m[1])
    return None


class Target:
    """What a command reads: a view of a set, or a page of a PDF, at a scale, with its origin and registration."""

    def __init__(self, a):
        self.view = self.corner = None
        self.kept = None
        if a.view:
            self.cat = Catalog(a.path)
            e = self.cat.entry(a.view)
            self.view = e["name"]
            self.superseded = e.get("superseded_by")
            pdf, n = self.cat.pdf_of(e)
            self.sh = Sheet(pdf, n)
            self.area = Catalog.area(e, self.sh)
            self.corner, reg_scale, self.kept = self.cat.registration(e["name"])
            own = own_scale(e)
        else:
            if not a.path.lower().endswith(".pdf"):
                fail(f"{a.path} is not a PDF: name a PDF and page, or a set and --view")
            self.cat = None
            self.superseded = None
            self.sh = Sheet(os.path.abspath(os.path.expanduser(a.path)), a.page)
            self.area = self.sh.rect
            reg_scale = own = None
        seen, whence = stated_scales(self.sh, self.area)
        if a.scale:
            self.k, self.scale_from = a.scale, "given"
        elif reg_scale:
            self.k, self.scale_from = reg_scale, f"registered in {self.kept}"
        elif own:
            self.k, self.scale_from = own, "the catalog's entry for the view"
        elif len(seen) == 1:
            self.k, self.scale_from = seen[0], whence + ": check one written figure against the lines (scale)"
        else:
            self.k = None
            self.scale_from = ("no scale is written" if not seen else "scales " + ", ".join(f"1:{v:g}" for v in seen) + " are written") + \
                ": look at the view and pass a scale"
        self.mm = PT * self.k if self.k else None
        self.org = self.area.tl
        if getattr(a, "box", None):
            if not self.mm:
                fail(f"a box is in real millimetres, and {self.scale_from}")
            x0, y0, x1, y1 = (float(v) / self.mm for v in a.box.split(","))
            self.area = pymupdf.Rect(self.org.x + min(x0, x1), self.org.y + min(y0, y1), self.org.x + max(x0, x1), self.org.y + max(y0, y1))

    def need_scale(self):
        if not self.k:
            fail(self.scale_from)

    def X(self, v):
        return self.r((v - self.org.x) * self.mm)

    def Y(self, v):
        return self.r((v - self.org.y) * self.mm)

    def r(self, v):
        return round(v, 1) if self.k < 10 else round(v)

    def model(self, x=None, y=None):
        if not self.corner:
            return None
        return [round(self.corner[0] + x / 1000, 3) if x is not None else None, round(self.corner[1] - y / 1000, 3) if y is not None else None]

    def head(self):
        h = {"pdf": self.sh.pdf, "page": self.sh.n, "scale": f"1:{self.k:g}" if self.k else None, "scaleFrom": self.scale_from,
             "origin": f"real mm from the top left corner of {'the view ' + self.view if self.view else 'the page'}, x right, y down"}
        if self.view:
            h["view"] = self.view
        if self.superseded:
            h["superseded_by"] = self.superseded
        if self.corner:
            h["registered"] = {"corner": list(self.corner), "kept": self.kept, "model": "metres: x = corner x + X / 1000, y = corner y - Y / 1000"}
        return h


# ---- reading ----------------------------------------------------------------------------------------------------

def cmd_text(a):
    t = Target(a)
    t.need_scale()
    rows = []
    for l in t.sh.lines_in(t.area):
        if a.pattern and not re.search(a.pattern, l["text"], re.I):
            continue
        x, y = t.X((l["r"].x0 + l["r"].x1) / 2), t.Y((l["r"].y0 + l["r"].y1) / 2)
        row = {"x": x, "y": y, "text": l["text"], "up": l["up"], "size": l["size"]}
        if t.corner:
            row["model"] = t.model(x, y)
        rows.append(row)
    rows.sort(key=lambda r: (r["y"], r["x"]))
    out({**t.head(), "count": len(rows), "rows": rows})


def joined(sh, area, i, layer=None, pen_min=0):
    """Lines that run one way (i = 0: up the sheet, 1: across), with the pieces of one line joined, dashes too."""
    L = {}
    for a_, b_, w, col, dashed, lay, curve in sh.segments():
        if curve or abs(a_[i] - b_[i]) > .06 or w < pen_min or (layer and not re.search(layer, lay, re.I)):
            continue
        if not area.tl[i] - .01 <= a_[i] <= area.br[i] + .01:
            continue
        lo, hi = sorted((a_[1 - i], b_[1 - i]))
        lo, hi = max(lo, area.tl[1 - i]), min(hi, area.br[1 - i])
        if hi < lo:
            continue
        L.setdefault((round(a_[i] / .06), w, col, lay), []).append([a_[i], lo, hi, w, col, lay, dashed])
    rows = []
    for q in L.values():
        q.sort(key=lambda s: s[1])
        cur = q[0] + [0]
        for s in q[1:]:
            gap = s[1] - cur[2]
            if gap <= 5.5 / PT:
                cur[2] = max(cur[2], s[2])
                cur[7] += gap > .3
                cur[6] = cur[6] or s[6]
            else:
                rows.append(cur)
                cur = s + [0]
        rows.append(cur)
    return rows


def cmd_lines(a):
    t = Target(a)
    t.need_scale()
    i = 0 if a.dir == "v" else 1
    f, g = (t.X, t.Y) if i == 0 else (t.Y, t.X)
    me, other = ("x", "y") if i == 0 else ("y", "x")
    rows, last = [], None
    for c, lo, hi, w, col, lay, dashed, gaps in sorted(r for r in joined(t.sh, t.area, i, a.layer, a.pen_min) if (r[2] - r[1]) * t.mm >= a.min):
        v = f(c)
        row = {me: v, "step": None if last is None else t.r(v - last), other + "From": g(lo), other + "To": g(hi), "long": t.r((hi - lo) * t.mm), "pen": w}
        if col and col != "#000000":
            row["colour"] = col
        if lay:
            row["layer"] = lay
        if dashed or gaps:
            row["dashed"] = True
        if t.corner:
            row["model" + me.upper()] = t.model(v, None)[0] if i == 0 else t.model(None, v)[1]
        rows.append(row)
        last = v
    out({**t.head(), "dir": "lines running up the sheet (x is constant)" if i == 0 else "lines running across (y is constant)",
         "count": len(rows), "rows": rows,
         "note": "Wall faces, dimension lines, tiles and furniture are all in here: the pen width and layer tell them apart, and a crop shows which is which."})


def cmd_pens(a):
    t = Target(a)
    P = {}
    for a_, b_, w, col, dashed, lay, curve in t.sh.segments():
        if not inside(a_, b_, t.area):
            continue
        k = (w, col, lay)
        p = P.setdefault(k, {"pen": w, "colour": col, "layer": lay, "pieces": 0, "paperMm": 0.0, "dashed": 0, "curves": 0})
        p["pieces"] += 1
        p["paperMm"] += math.dist(a_, b_) * PT
        p["dashed"] += dashed
        p["curves"] += curve
    rows = sorted(P.values(), key=lambda p: (-p["pen"], -p["paperMm"]))
    for p in rows:
        p["paperMm"] = round(p["paperMm"])
        if t.mm:
            p["realMm"] = round(p["paperMm"] / PT * t.mm)
        for k in ("layer", "colour"):
            if not p[k]:
                del p[k]
    out({**t.head(), "pens": rows[:60], "note": "Pen 0 is a filled shape (hatching, solid fills). Walls are usually the widest pens, dimension lines among the thinnest."})


def cmd_crop(a):
    t = Target(a)
    area = t.area & t.sh.rect
    if area.is_empty:
        fail("the box lies outside the page")
    dpi = max(36, min(a.dpi, int(a.max_px * 72 / max(area.width, area.height))))
    z = dpi / 72
    pix = t.sh.page.get_pixmap(dpi=dpi, clip=area)
    doc = pymupdf.open()
    p = doc.new_page(width=area.width, height=area.height)
    p.insert_image(p.rect, pixmap=pix)
    step = None
    if t.mm:
        step = next(v for v in (1, 2, 5, 10, 20, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000) if max(area.width, area.height) * t.mm / v <= 16)
        for i, (lo, hi) in enumerate(((t.X(area.x0), t.X(area.x1)), (t.Y(area.y0), t.Y(area.y1)))):
            v = math.ceil(lo / step) * step
            while v < hi:
                q = (v - lo) / t.mm
                e = 10 / z
                if i == 0:
                    p.draw_line((q, 0), (q, e), color=(1, 0, 0), width=1.2 / z)
                    p.insert_text((q + 2 / z, 20 / z), f"{v:g}", fontsize=16 / z, color=(1, 0, 0))
                else:
                    p.draw_line((0, q), (e, q), color=(1, 0, 0), width=1.2 / z)
                    p.insert_text((e + 2 / z, q + 6 / z), f"{v:g}", fontsize=16 / z, color=(1, 0, 0))
                v += step
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    p.get_pixmap(dpi=dpi).save(a.out)
    out({**t.head(), "wrote": os.path.abspath(a.out), "dpi": dpi, "px": [pix.width, pix.height],
         "ruler": f"red ticks every {step} real mm, counted from the {'view' if t.view else 'page'}'s top left" if step else "no ruler: the scale is not known",
         "boxMm": [t.X(area.x0), t.Y(area.y0), t.X(area.x1), t.Y(area.y1)] if t.mm else None})


def cmd_scale(a):
    t = Target(a)
    seen, whence = stated_scales(t.sh, t.area)
    segs = [(a_, b_) for a_, b_, w, col, dashed, lay, curve in t.sh.segments() if not curve and inside(a_, b_, t.area + (-20, -20, 20, 20))]
    hs = [s for s in segs if abs(s[0][1] - s[1][1]) < .2]
    vs = [s for s in segs if abs(s[0][0] - s[1][0]) < .2]
    near = 6 / PT
    checked = []
    for l in t.sh.lines_in(t.area):
        value = figure_mm(l["text"])
        if not value:
            continue
        cx, cy = (l["r"].x0 + l["r"].x1) / 2, (l["r"].y0 + l["r"].y1) / 2
        if l["up"]:
            cands = [abs(s[0][1] - s[1][1]) for s in vs if abs(s[0][0] - cx) < near and min(s[0][1], s[1][1]) - 1 <= cy <= max(s[0][1], s[1][1]) + 1]
            pieces = sorted((min(s[0][1], s[1][1]), max(s[0][1], s[1][1]), round(s[0][0], 1)) for s in vs if abs(s[0][0] - cx) < near)
            centre = cy
        else:
            cands = [abs(s[0][0] - s[1][0]) for s in hs if abs(s[0][1] - cy) < near and min(s[0][0], s[1][0]) - 1 <= cx <= max(s[0][0], s[1][0]) + 1]
            pieces = sorted((min(s[0][0], s[1][0]), max(s[0][0], s[1][0]), round(s[0][1], 1)) for s in hs if abs(s[0][1] - cy) < near)
            centre = cx
        for p, q in zip(pieces, pieces[1:]):                                  # a figure written in a gap of its line
            if p[2] == q[2] and p[1] <= centre <= q[0] and q[0] - p[1] < 30 / PT:
                cands.append(q[1] - p[0])
        implied = sorted({round(value / (ln * PT), 3) for ln in cands if ln * PT >= 1})
        fits = {}
        for v in implied:
            st = min(STANDARD, key=lambda s: abs(math.log(v / s)))
            if abs(math.log(v / st)) < .02:
                fits.setdefault(st, v)
        checked.append({"figure": l["text"], "mm": value, "at": [round(cx * PT), round(cy * PT)], "up": l["up"], "fits": fits, "implied": implied})
    votes = {}
    for r in checked:
        for st in r["fits"]:
            votes[st] = votes.get(st, 0) + 1
    top = max(votes, key=lambda k: (votes[k], k == t.k)) if votes else None
    cluster = None                                                            # figures that agree with each other on any ratio
    for v in {v for r in checked for v in r["implied"]}:
        n = sum(any(abs(math.log(u / v)) < .02 for u in r["implied"]) for r in checked)
        if cluster is None or n > cluster[1]:
            cluster = (v, n)
    if cluster:                                                               # the ratio: the median of the agreeing figures
        near_ = sorted(u for r in checked for u in r["implied"] if abs(math.log(u / cluster[0])) < .02)
        cluster = (near_[len(near_) // 2], cluster[1])
    verdict = None
    if top:
        verdict = f"{votes[top]} of {len(checked)} written figures measure at 1:{top:g} against the line they sit on" + (
            "" if not t.k else (", which agrees with the scale in use" if top == t.k else f", but the scale in use is 1:{t.k:g} ({t.scale_from})"))
    if cluster and cluster[1] >= 3 and cluster[1] > votes.get(top, 0) * 1.5:
        verdict = (f"{cluster[1]} of {len(checked)} written figures agree with each other at 1:{cluster[0]:.4g}, which is no standard scale: "
                   f"the sheet is probably printed at another size than it was drawn for. Pass scale {cluster[0]:.4g} to read it.")
        top = None
    disagree = [{"figure": r["figure"], "at": r["at"], "fitsScales": [f"1:{k:g}" for k in r["fits"]] or "no line under it gives a standard scale"}
                for r in checked if top is not None and top not in r["fits"]]
    out({**t.head(), "written": [f"1:{v:g}" for v in seen], "writtenWhere": whence, "figures": len(checked),
         "byScale": {f"1:{k:g}": v for k, v in sorted(votes.items())},
         **({"agreeAt": f"1:{cluster[0]:.4g}", "agreeing": cluster[1]} if cluster else {}),
         "verdict": verdict or "no written figure sits on a line that gives a standard scale: crop the view and check one dimension by hand",
         "disagree": disagree[:20], "atPaperMm": "figure positions are in paper mm from the page's top left"})


def cmd_stair(a):
    t = Target(a)
    t.need_scale()
    runs = []
    for i in (0, 1):
        rows = [r for r in joined(t.sh, t.area, i) if (r[2] - r[1]) * t.mm >= a.min]
        groups = {}
        for r in rows:
            groups.setdefault((round(math.log((r[2] - r[1]) * t.mm) / .08), r[3]), []).append(r)
        for q in groups.values():
            q.sort(key=lambda r: r[0])
            cs = [q[0]]
            for r in q[1:]:
                if r[0] - cs[-1][0] < .3:
                    continue
                cs.append(r)
            k = 0
            while k < len(cs) - 2:
                step = cs[k + 1][0] - cs[k][0]
                j = k + 1
                while j + 1 < len(cs) and abs((cs[j + 1][0] - cs[j][0]) - step) <= max(.06 * step, .4):
                    j += 1
                if j - k + 1 >= 3:
                    run = cs[k:j + 1]
                    f, g = (t.X, t.Y) if i == 0 else (t.Y, t.X)
                    runs.append({"lines": len(run), "spacing": t.r((run[-1][0] - run[0][0]) / (len(run) - 1) * t.mm),
                                 "runs": "across the sheet (lines stand up it)" if i == 0 else "up the sheet (lines lie across it)",
                                 "first": f(run[0][0]), "last": f(run[-1][0]), "flightLong": t.r((run[-1][0] - run[0][0]) * t.mm),
                                 "width": t.r((max(r[2] for r in run) - min(r[1] for r in run)) * t.mm),
                                 "widthFrom": g(min(r[1] for r in run)), "widthTo": g(max(r[2] for r in run)), "pen": run[0][3]})
                k = j
    runs.sort(key=lambda r: -r["lines"])
    words = [{"x": t.X((l["r"].x0 + l["r"].x1) / 2), "y": t.Y((l["r"].y0 + l["r"].y1) / 2), "text": l["text"]}
             for l in t.sh.lines_in(t.area + (-60, -60, 60, 60))
             if re.search(r"\b(up|dn|down)\b|\d+\s*[x×@]\s*\d+|\b[RG]\s*=|riser|tread|going|rise|stair|step|landing|ffl|level|^[+-]?\d+[.,]\d{3}$", l["text"], re.I)]
    out({**t.head(), "runs": runs[:8], "words": words[:30],
         "rule": "On a plan, each step line is a riser: a run of n step lines drawn from the first riser to the last is n risers and n - 1 treads, and the spacing is the going. Check whether the flight's ends are drawn as step lines on a crop, and the rise in the words or on a section."})


# ---- the set ------------------------------------------------------------------------------------------------------

def page_info(cat, pdf, n, tb=True):
    sh = Sheet(pdf, n)
    segs = len(sh.segments())
    words = len(sh.text_lines())
    pics = len(sh.page.get_images())
    info = {"pdf": os.path.relpath(pdf, cat.folder), "page": n, "paper": paper(sh.rect), "rotation": sh.page.rotation,
            "lines": segs, "texts": words,
            "kind": "vector" if segs > 50 else ("a picture only: no lines to measure, ask for the CAD export" if pics else "vector, few lines")}
    if tb:
        info.update(title_block(sh))
    info["views"] = [v["name"] for v in cat.views if not v.get("superseded_by") and same_page(cat, v, pdf, n)]
    return info, sh


def same_page(cat, v, pdf, n):
    if v.get("pdf"):
        return os.path.normpath(os.path.join(cat.folder, v["pdf"])) == os.path.normpath(pdf) and int(v.get("page", 1)) == n
    m = re.match(r"(.*)_p(\d+)\.png$", os.path.basename(v.get("source", "")))
    return bool(m) and m[1] == slug(os.path.basename(pdf)) and int(m[2]) == n


def cmd_sheets(a):
    cat = Catalog(a.path)
    pdfs = [os.path.abspath(a.path)] if a.path.lower().endswith(".pdf") else cat.pdfs()
    if not pdfs:
        fail(f"no PDF under {cat.pdfroot}")
    pages = []
    for pdf in pdfs:
        for n in range(1, len(pymupdf.open(pdf)) + 1):
            if len(pages) >= a.max_pages:
                break
            pages.append(page_info(cat, pdf, n)[0])
    out({"set": cat.folder, "catalog": cat.file if os.path.isfile(cat.file) else None, "views": len(cat.views), "pages": pages,
         "rule": "Which drawing counts: the owner's word, then the highest status (CONSTRUCTION, TENDER, COUNCIL, INFORMATION), then the later date."})


def cmd_find(a):
    cat = Catalog(a.path)
    pdfs = [os.path.abspath(a.path)] if a.path.lower().endswith(".pdf") else cat.pdfs()
    hits, seen = [], 0
    for pdf in pdfs:
        for n in range(1, len(pymupdf.open(pdf)) + 1):
            seen += 1
            if seen > a.max_pages:
                break
            sh = Sheet(pdf, n)
            found = [l for l in sh.text_lines() if re.search(a.pattern, l["text"], re.I)]
            if not found:
                continue
            tb = title_block(sh)
            views = [(v, Catalog.area(v, sh)) for v in cat.views if same_page(cat, v, pdf, n)]
            rows = []
            for l in found:
                c = pymupdf.Point((l["r"].x0 + l["r"].x1) / 2, (l["r"].y0 + l["r"].y1) / 2)
                v = next(((v, r) for v, r in views if r.contains(c) and not v.get("superseded_by")), None) or next(((v, r) for v, r in views if r.contains(c)), None)
                row = {"text": l["text"], "paperMm": [round(c.x * PT), round(c.y * PT)]}
                if v:
                    row["view"] = v[0]["name"]
                    k = own_scale(v[0]) or (cat.registration(v[0]["name"])[1])
                    if k:
                        row["viewMm"] = [round((c.x - v[1].x0) * PT * k), round((c.y - v[1].y0) * PT * k)]
                rows.append(row)
            hits.append({"pdf": os.path.relpath(pdf, cat.folder), "page": n, "number": tb["number"], "status": tb["status"], "rank": tb["rank"],
                         "revision": tb["revision"], "date": tb["date"], "hits": rows[:a.max_hits], "more": max(0, len(rows) - a.max_hits)})
    hits.sort(key=lambda h: (-h["rank"], h["date"] or ""), reverse=False)
    hits.sort(key=lambda h: (h["rank"], h["date"] or ""), reverse=True)
    out({"set": cat.folder, "pattern": a.pattern, "sheets": hits,
         "order": "Sheets are listed in the order the rule puts them: the highest status first, then the later date. The owner's word overrides it."})


# ---- views and the catalog ---------------------------------------------------------------------------------------

def propose(sh, gap_mm, min_mm):
    """Views found from the lines: pieces of drawing closer than gap_mm on paper belong to one view."""
    W, H = sh.rect.width, sh.rect.height
    cell = 2 / PT
    occ = {}
    segs = sh.segments()
    for idx, (a_, b_, w, col, dashed, lay, curve) in enumerate(segs):
        if abs(a_[0] - b_[0]) > W * .6 or abs(a_[1] - b_[1]) > H * .6:
            continue                                                            # the frame and the title block's long rules
        n = max(1, int(math.dist(a_, b_) / (cell / 2)))
        for s in range(n + 1):
            x = a_[0] + (b_[0] - a_[0]) * s / n
            y = a_[1] + (b_[1] - a_[1]) * s / n
            occ.setdefault((int(x // cell), int(y // cell)), idx)
    # The long lines left out above (the frame, the title block's border) are walls: no view reaches across one.
    vlong = [(a_[0], min(a_[1], b_[1]), max(a_[1], b_[1])) for a_, b_, *_ in segs if abs(a_[0] - b_[0]) < .5 and abs(a_[1] - b_[1]) > H * .6]
    hlong = [(a_[1], min(a_[0], b_[0]), max(a_[0], b_[0])) for a_, b_, *_ in segs if abs(a_[1] - b_[1]) < .5 and abs(a_[0] - b_[0]) > W * .6]
    region = {}
    for c in occ:
        x, y = (c[0] + .5) * cell, (c[1] + .5) * cell
        region[c] = (sum(1 for lx, y0, y1 in vlong if lx < x and y0 <= y <= y1), sum(1 for ly, x0, x1 in hlong if ly < y and x0 <= x <= x1))
    r = max(1, round(gap_mm / 2))
    offs = [(dx, dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1)]
    comp, comps = {}, []
    for c in occ:
        if c in comp:
            continue
        k = len(comps)
        comp[c] = k
        stack, cells = [c], []
        while stack:
            p = stack.pop()
            cells.append(p)
            for dx, dy in offs:
                q = (p[0] + dx, p[1] + dy)
                if q in occ and q not in comp and region[q] == region[p]:
                    comp[q] = k
                    stack.append(q)
        comps.append(cells)
    boxes = []
    for cells in comps:
        idxs = {occ[c] for c in cells}
        xs = [v for i in idxs for v in (segs[i][0][0], segs[i][1][0])]
        ys = [v for i in idxs for v in (segs[i][0][1], segs[i][1][1])]
        boxes.append([min(xs), min(ys), max(xs), max(ys), len(idxs)])
    merged = True
    while merged:                                                               # boxes that overlap are one view
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                p, q = boxes[i], boxes[j]
                if p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]:
                    boxes[i] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3]), p[4] + q[4]]
                    del boxes[j]
                    merged = True
                    break
            if merged:
                break
    def thin(b):
        return min(b[2] - b[0], b[3] - b[1]) * PT < 15
    attached = True
    while attached:                                                             # a dimension chain beside a view belongs to it
        attached = False
        for i, p in enumerate(boxes):
            if not thin(p):
                continue
            best = None
            for j, q in enumerate(boxes):
                if j == i or thin(q):
                    continue
                gap = max(q[0] - p[2], p[0] - q[2], q[1] - p[3], p[1] - q[3], 0) * PT
                along = (min(p[2], q[2]) - max(p[0], q[0])) / max(p[2] - p[0], 1e-6) if p[2] - p[0] > p[3] - p[1] else \
                        (min(p[3], q[3]) - max(p[1], q[1])) / max(p[3] - p[1], 1e-6)
                if gap < 25 and along > .5 and (best is None or gap < best[0]):
                    best = (gap, j)
            if best:
                q = boxes[best[1]]
                boxes[best[1]] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3]), p[4] + q[4]]
                del boxes[i]
                attached = True
                break
    boxes = [b for b in boxes if max(b[2] - b[0], b[3] - b[1]) * PT >= min_mm]
    boxes.sort(key=lambda b: (round(b[1] * PT / 60), b[0]))
    L = sh.text_lines()
    found = []
    for n, (x0, y0, x1, y1, pieces) in enumerate(boxes, 1):
        around = pymupdf.Rect(x0 - 10 / PT, y0 - 10 / PT, x1 + 10 / PT, y1 + 25 / PT)
        texts = sh.lines_in(around)
        labels = sorted((l for l in texts if re.search(VIEW_WORDS, l["text"], re.I) and len(l["text"]) < 80), key=lambda l: -l["size"])
        scales = sorted({at_paper(sh, k, s) for l in texts for k, s in scales_in(l["text"]) if re.search(r"\bscale|" + VIEW_WORDS, l["text"], re.I) or s})
        tb = any(re.search(r"\b(status|scale|drawing|dwg|rev|date|client|project|drawn|checked)\b", l["text"], re.I) for l in sh.lines_in(pymupdf.Rect(x0, y0, x1, y1))) \
            and ((x0 + x1) / 2 > W * .7 or (y0 + y1) / 2 > H * .8)
        m = 3 / PT
        bx = [max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)]
        found.append({"n": n, "boxMm": [round(v * PT) for v in bx], "sizeMm": [round((bx[2] - bx[0]) * PT), round((bx[3] - bx[1]) * PT)],
                      "box_px": [round(bx[0] * DPI / 72), round(bx[1] * DPI / 72), round((bx[2] - bx[0]) * DPI / 72), round((bx[3] - bx[1]) * DPI / 72)],
                      "pieces": pieces, "labels": [l["text"] for l in labels[:3]], "scales": [f"1:{k:g}" for k in scales],
                      **({"kind": "the title block, it seems"} if tb else {})})
    return found


def overlay(sh, boxes, path, max_px=2000):
    dpi = min(150, int(max_px * 72 / max(sh.rect.width, sh.rect.height)))
    z = dpi / 72
    pix = sh.page.get_pixmap(dpi=dpi)
    doc = pymupdf.open()
    p = doc.new_page(width=sh.rect.width, height=sh.rect.height)
    p.insert_image(p.rect, pixmap=pix)
    for b in boxes:
        r = pymupdf.Rect(*(v / PT for v in b["boxMm"]))
        p.draw_rect(r, color=(.85, 0, 0), width=2.5 / z)
        tag = pymupdf.Rect(r.x0, r.y0, r.x0 + 34 / z, r.y0 + 26 / z)
        p.draw_rect(tag, color=(.85, 0, 0), fill=(.85, 0, 0))
        p.insert_text((r.x0 + 5 / z, r.y0 + 20 / z), str(b["n"]), fontsize=20 / z, color=(1, 1, 1))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    p.get_pixmap(dpi=dpi).save(path)
    return dpi


def cmd_views(a):
    pdf = os.path.abspath(os.path.expanduser(a.path))
    sh = Sheet(pdf, a.page)
    boxes = propose(sh, a.gap, a.min)
    res = {"pdf": pdf, "page": a.page, "paper": paper(sh.rect), "views": boxes,
           "note": "Boxes are paper mm from the page's top left (boxMm: left, top, right, bottom) and 150 dpi pixels (box_px: left, top, width, height), as the catalog keeps them. Found from the lines, so look at the picture: two views drawn close together come as one box, and a view's dimension chains far from it can come as their own."}
    if a.out:
        res["picture"] = os.path.abspath(a.out)
        res["pictureDpi"] = overlay(sh, boxes, a.out)
    out(res)


def cmd_render(a):
    sh = Sheet(os.path.abspath(os.path.expanduser(a.path)), a.page)
    dpi = min(a.dpi, int(a.max_px * 72 / max(sh.rect.width, sh.rect.height)))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    pix = sh.page.get_pixmap(dpi=dpi)
    pix.save(a.out)
    out({"pdf": sh.pdf, "page": a.page, "wrote": os.path.abspath(a.out), "dpi": dpi, "px": [pix.width, pix.height], "paper": paper(sh.rect)})


def cmd_catalog(a):
    cat = Catalog(a.path)
    if not a.write:
        rows = []
        for v in cat.views:
            pdf, n = cat.pdf_of(v)
            corner, k, kept = cat.registration(v["name"])
            rows.append({k_: v[k_] for k_ in ("name", "title", "group", "status", "sheet", "revision", "date", "superseded_by") if v.get(k_)} |
                        {"pdf": os.path.relpath(pdf, cat.folder), "page": n, "scale": own_scale(v) or k, **({"registered": list(corner)} if corner else {})})
        out({"set": cat.folder, "catalog": cat.file if os.path.isfile(cat.file) else None, "views": rows,
             "index": os.path.join(cat.folder, "index.html") if os.path.isfile(os.path.join(cat.folder, "index.html")) else None})
        return
    new = json.load(sys.stdin if a.write == "-" else open(a.write))
    if isinstance(new, dict):
        new = new.get("views", [new])
    keep = {v["name"]: v for v in cat.views}
    problems = []
    for e in new:
        name = e.get("name", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            problems.append(f'"{name}": a name is lower case words joined by hyphens, such as ground-floor or section-a-a')
            continue
        if e.get("remove"):
            keep.pop(name, None)
            continue
        old = keep.get(name, {})
        e = {**old, **e}
        pdf = os.path.normpath(os.path.join(cat.folder, e["pdf"])) if e.get("pdf") else None
        if not pdf and e.get("source"):
            pdf, n = cat.pdf_of(e)
            e["page"] = n
        if not pdf or not os.path.isfile(pdf):
            problems.append(f'"{name}": no PDF {e.get("pdf")}')
            continue
        n = int(e.get("page", 1))
        sh = Sheet(pdf, n)
        if e.get("box_mm"):
            x0, y0, x1, y1 = e.pop("box_mm")
            e["box_px"] = [round(x0 / PT * DPI / 72), round(y0 / PT * DPI / 72), round((x1 - x0) / PT * DPI / 72), round((y1 - y0) / PT * DPI / 72)]
        if not e.get("box_px"):
            problems.append(f'"{name}": give box_px [left, top, width, height] in 150 dpi pixels, or box_mm [left, top, right, bottom] in paper mm')
            continue
        e.setdefault("title", name.replace("-", " ").capitalize())
        e.setdefault("group", "views")
        e["pdf"], e["page"] = os.path.relpath(pdf, cat.folder), n
        e["source"] = f"sheets/{slug(os.path.basename(pdf))}_p{n}.png"
        keep[name] = {k: e[k] for k in ("name", "title", "group", "source", "box_px", "status", "sheet", "revision", "date", "scale", "superseded_by", "corner", "pdf", "page") if e.get(k) not in (None, "")}
    if problems:
        fail("nothing was written: " + "; ".join(problems))
    views = list(keep.values())
    os.makedirs(cat.folder, exist_ok=True)
    with open(cat.file, "w") as f:
        f.write("[\n" + ",\n".join(" " + json.dumps(v, ensure_ascii=False) for v in views) + "\n]\n")
    pictures = 0
    cards = {}
    for v in views:
        pdf, n = cat.pdf_of(v)
        sheet_png = os.path.join(cat.folder, v["source"])
        sh = Sheet(pdf, n)
        if not os.path.exists(sheet_png) or os.path.getmtime(sheet_png) < os.path.getmtime(pdf):
            os.makedirs(os.path.dirname(sheet_png), exist_ok=True)
            sh.page.get_pixmap(dpi=DPI).save(sheet_png)
        png = os.path.join(cat.folder, "panels", v["group"], v["name"] + ".png")
        os.makedirs(os.path.dirname(png), exist_ok=True)
        sh.page.get_pixmap(dpi=DPI, clip=Catalog.area(v, sh) & sh.rect).save(png)
        pictures += 1
        if not v.get("superseded_by"):
            cards.setdefault(v["group"], []).append(v)
    title = a.title or os.path.basename(os.path.dirname(cat.folder) if os.path.basename(cat.folder) == "plans" else cat.folder)
    part = "".join(
        f'<section><h2>{html.escape(g.replace("-", " ").capitalize())}</h2><div>' + "".join(
            f'<a href="panels/{g}/{v["name"]}.png"><img loading="lazy" src="panels/{g}/{v["name"]}.png" alt=""><b>{html.escape(v["title"])}</b>'
            f'<code>{v["name"]}</code><span>{html.escape(" · ".join(str(v[k]) for k in ("sheet", "status", "revision", "date") if v.get(k)))}</span></a>'
            for v in vs) + "</div></section>" for g, vs in cards.items())
    with open(os.path.join(cat.folder, "index.html"), "w") as f:
        f.write(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}: drawings</title>
<style>body{{margin:24px;font:15px/1.45 system-ui,sans-serif;color:#1d2429;background:#f3f4f2}}h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:17px;margin:28px 0 10px}}
section div{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}}a{{display:grid;gap:2px;background:#fff;border:1px solid #d9dcd8;border-radius:8px;padding:10px;color:inherit;text-decoration:none}}
a:hover{{border-color:#2b6cb0}}img{{width:100%;height:190px;object-fit:contain}}code{{font-size:13px;color:#2b6cb0}}span{{font-size:13px;color:#5b666d}}</style>
<h1>{html.escape(title)}: drawings</h1>{part}</html>""")
    out({"wrote": cat.file, "views": len(views), "shown": sum(map(len, cards.values())), "pictures": pictures, "index": os.path.join(cat.folder, "index.html")})


# ---- registering a view to a model ------------------------------------------------------------------------------

def toml_sheet(text, name, corner, k):
    lines = [f"corner = [{corner[0]}, {corner[1]}]"] + ([f"scale = {k:g}"] if k else [])
    m = re.search(r"^\[plans\.sheets\." + re.escape(name) + r"\][^\n]*\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if m:
        body = m.group(1)
        for line in lines:
            key = line.split(" ")[0]
            body, hit = re.subn(rf"^{key}\s*=[^\n#]*", line, body, count=1, flags=re.M)
            if not hit:
                body = line + "\n" + body
        return text[:m.start(1)] + body + text[m.end(1):]
    block = f"[plans.sheets.{name}]\n" + "\n".join(lines) + "\n\n"
    tables = list(re.finditer(r"^\[plans(\.[^\]]+)?\][^\n]*\n.*?(?=^\[|\Z)", text, re.M | re.S))
    at = tables[-1].end() if tables else len(text)
    return text[:at] + ("" if text[:at].endswith("\n\n") or not text[:at] else "\n") + block + text[at:]


def cmd_register(a):
    t = Target(a)
    if not t.view:
        fail("register a view of a set: name the set and --view")
    t.need_scale()
    pts = json.loads(a.points)
    if not pts or not all("sheet" in p and "model" in p for p in pts):
        fail('points: [{"sheet": [X, Y], "model": [x, y]}, ...]: X, Y in the view\'s real mm, x, y in model metres')
    (X, Y), (x, y) = pts[0]["sheet"], pts[0]["model"]
    corner = [round(x - X / 1000, 4), round(y + Y / 1000, 4)]
    checks = []
    for p in pts[1:]:
        (X2, Y2), (x2, y2) = p["sheet"], p["model"]
        pred = [round(corner[0] + X2 / 1000, 4), round(corner[1] - Y2 / 1000, 4)]
        checks.append({"sheet": [X2, Y2], "model": [x2, y2], "registered": pred, "offMm": [round((pred[0] - x2) * 1000), round((pred[1] - y2) * 1000)]})
    res = {**t.head(), "corner": corner, "scale": t.k, "checks": checks}
    if len(pts) > 1:
        far = max(pts[1:], key=lambda p: math.dist(p["sheet"], pts[0]["sheet"]))
        ds = math.dist(far["sheet"], pts[0]["sheet"]) / 1000
        dm = math.dist(far["model"], pts[0]["model"])
        if ds > 0:
            res["lengthRatio"] = round(dm / ds, 4)
            if abs(dm / ds - 1) > .005:
                res["warning"] = f"model distance / sheet distance is {dm / ds:.4f}: the scale may be 1:{t.k * dm / ds:g}, or a point is misread"
    else:
        res["warning"] = "one point gives the corner but checks nothing: add a second point far from the first"
    if a.write:
        cat = t.cat
        if cat.home:
            text = open(cat.home[0]).read()
            new = toml_sheet(text, t.view, corner, t.k)
            tomllib.loads(new)
            with open(cat.home[0], "w") as f:
                f.write(new)
            res["wrote"] = f"{cat.home[0]} [plans.sheets.{t.view}]"
        else:
            for v in cat.views:
                if v["name"] == t.view:
                    v["corner"], v["scale"] = corner, t.k
            with open(cat.file, "w") as f:
                f.write("[\n" + ",\n".join(" " + json.dumps(v, ensure_ascii=False) for v in cat.views) + "\n]\n")
            res["wrote"] = f"{cat.file} ({t.view})"
    out(res)


# ---- the command line ---------------------------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="c", required=True)

    def target(q, box=True):
        q.add_argument("path", help="a drawing set (folder, panels.json, house folder) with --view, or a PDF")
        q.add_argument("--view")
        q.add_argument("--page", type=int, default=1)
        q.add_argument("--scale", type=float)
        if box:
            q.add_argument("--box", help="x0,y0,x1,y1 in real mm from the view's top left")
        return q

    q = target(s.add_parser("text")); q.add_argument("--pattern")
    q = target(s.add_parser("lines")); q.add_argument("--dir", choices=["v", "h"], default="v"); q.add_argument("--min", type=float, default=300); q.add_argument("--layer"); q.add_argument("--pen-min", type=float, default=0)
    q = target(s.add_parser("pens"))
    q = target(s.add_parser("crop")); q.add_argument("--out", required=True); q.add_argument("--dpi", type=int, default=400); q.add_argument("--max-px", type=int, default=2000)
    q = target(s.add_parser("scale"))
    q = target(s.add_parser("stair")); q.add_argument("--min", type=float, default=400)
    q = target(s.add_parser("register"), box=False); q.add_argument("--points", required=True); q.add_argument("--write", action="store_true")
    q = s.add_parser("sheets"); q.add_argument("path"); q.add_argument("--max-pages", type=int, default=200)
    q = s.add_parser("find"); q.add_argument("path"); q.add_argument("pattern"); q.add_argument("--max-pages", type=int, default=400); q.add_argument("--max-hits", type=int, default=12)
    q = s.add_parser("views"); q.add_argument("path"); q.add_argument("--page", type=int, default=1); q.add_argument("--gap", type=float, default=8); q.add_argument("--min", type=float, default=25); q.add_argument("--out")
    q = s.add_parser("render"); q.add_argument("path"); q.add_argument("--page", type=int, default=1); q.add_argument("--dpi", type=int, default=150); q.add_argument("--max-px", type=int, default=2400); q.add_argument("--out", required=True)
    q = s.add_parser("catalog"); q.add_argument("path"); q.add_argument("--write", help="a JSON file of views to add or change, or - for stdin"); q.add_argument("--title")
    a = p.parse_args()
    try:
        run_command(a)
    except SystemExit:
        raise
    except Exception as e:                                                      # one plain line, never a traceback
        fail(f"{os.path.basename(getattr(a, 'path', '') or '')}: {type(e).__name__}: {e}".lstrip(": "))


def run_command(a):
    {"text": cmd_text, "lines": cmd_lines, "pens": cmd_pens, "crop": cmd_crop, "scale": cmd_scale, "stair": cmd_stair, "register": cmd_register,
     "sheets": cmd_sheets, "find": cmd_find, "views": cmd_views, "render": cmd_render, "catalog": cmd_catalog}[a.c](a)


if __name__ == "__main__":
    main()
