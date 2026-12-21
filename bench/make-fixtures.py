"""Draws the bench's second drawing set: Nanny Ogg's shed in Lancre, on three sheets that disagree.

    .venv/bin/python bench/make-fixtures.py          # bench/fixtures/ogg-shed/*.pdf

S-01 Rev A (TENDER, 3 Feb 2026) draws the shed 3000 long. S-01 Rev C (CONSTRUCTION, 14 Apr 2026) lengthens it to 3600
and moves the door. E-01 (INFORMATION, 20 May 2026) is the latest sheet but still draws the 3000 outline. By the rule
(highest status, then the later date) the length is 3600, from S-01 Rev C. The shed is made up.
"""
import os

import pymupdf

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "ogg-shed")
A3 = (420, 297)


class Sheet:
    def __init__(self, doc, title, number, rev, status, date, scale, at):
        self.page, self.k, self.at = doc.new_page(width=A3[0] * 72 / 25.4, height=A3[1] * 72 / 25.4), scale, at
        w, h = A3
        self.box(8, 8, w - 8, h - 8, .7)
        self.box(w - 118, h - 48, w - 8, h - 8, .5)
        for i, line in enumerate(("NANNY OGG'S SHED, LANCRE", title, f"Drawing {number}    Rev {rev}", f"Status {status}", f"Date {date}", f"Scale 1:{scale} @ A3")):
            self.page.insert_text(self.pt(w - 114, h - 41 + 6.2 * i), line, fontsize=9 if i else 11, fontname="helv")

    @staticmethod
    def pt(x, y):
        return pymupdf.Point(x * 72 / 25.4, y * 72 / 25.4)

    def to(self, X, Y):
        return self.pt(self.at[0] + X / self.k, self.at[1] + Y / self.k)

    def box(self, x0, y0, x1, y1, w):
        self.page.draw_rect(pymupdf.Rect(self.pt(x0, y0), self.pt(x1, y1)), width=w)

    def line(self, X0, Y0, X1, Y1, w=.5, dashes=None):
        self.page.draw_line(self.to(X0, Y0), self.to(X1, Y1), width=w, dashes=dashes)

    def rect(self, X0, Y0, X1, Y1, w=.5):
        for a in ((X0, Y0, X1, Y0), (X1, Y0, X1, Y1), (X1, Y1, X0, Y1), (X0, Y1, X0, Y0)):
            self.line(*a, w)

    def text(self, X, Y, words, size=8):
        p = self.to(X, Y)
        self.page.insert_text((p.x - pymupdf.get_text_length(words, "helv", size) / 2, p.y), words, fontsize=size, fontname="helv")

    def chain(self, stops, at, way="h"):
        for p, q in zip(stops, stops[1:]):
            self.line(*((p, at, q, at) if way == "h" else (at, p, at, q)), .25)
            m = (p + q) / 2
            if way == "h":
                self.text(m, at - 25, f"{q - p}", 6)
            else:
                a = self.to(at - 25, m)
                self.page.insert_text((a.x, a.y + pymupdf.get_text_length(f"{q - p}", "helv", 6) / 2), f"{q - p}", fontsize=6, fontname="helv", rotate=90)
        for s in stops:
            self.line(*((s, at - 40, s, at + 40) if way == "h" else (at - 40, s, at + 40, s)), .25)

    def shed(self, long, door, ridge):
        """Plan: walls 100 thick, a door in the front wall. Front elevation to the right, floor on a 150 base."""
        for X0, Y0, X1, Y1 in ((0, 0, long, 100), (0, 2300, door[0], 2400), (door[1], 2300, long, 2400), (0, 100, 100, 2300), (long - 100, 100, long, 2300)):
            self.rect(X0, Y0, X1, Y1, .8)
        self.text(long / 2, 1250, "SHED", 9)
        self.text(long / 2, 1550, "FFL +150", 7)
        self.chain([0, door[0], door[1], long], 2900)
        self.chain([0, long], 3300)
        self.chain([0, 2400], -500, "v")
        self.text(long / 2, 3900, "PLAN", 9)
        E = long + 900                                          # the front elevation, ground at Y 2400
        self.line(E - 300, 2400, E + long + 300, 2400, .8)
        self.rect(E, 2400 - 2100, E + long, 2400 - 150, .8)
        self.line(E - 150, 2400 - 2100, E + long / 2, 2400 - ridge, .8)
        self.line(E + long / 2, 2400 - ridge, E + long + 150, 2400 - 2100, .8)
        self.rect(E + door[0], 2400 - 150 - 1950, E + door[1], 2400 - 150, .5)
        self.chain([2400 - ridge, 2400 - 2100, 2400 - 150, 2400], E + long + 400, "v")
        self.text(E + long / 2, 2950, "FRONT ELEVATION", 9)
        self.text(E + long / 2, 2400 - ridge - 250, f"RIDGE +{ridge}", 7)


os.makedirs(HERE, exist_ok=True)
for file, rev, status, date, long, door, ridge, title in (
        ("ogg-shed-S-01-revA.pdf", "A", "TENDER", "03/02/2026", 3000, (300, 1200), 2700, "SHED: PLAN AND FRONT ELEVATION"),
        ("ogg-shed-S-01-revC.pdf", "C", "CONSTRUCTION", "14/04/2026", 3600, (1350, 2250), 2800, "SHED: PLAN AND FRONT ELEVATION")):
    doc = pymupdf.open()
    Sheet(doc, title, "S-01", rev, status, date, 25, (50, 75)).shed(long, door, ridge)
    doc.save(os.path.join(HERE, file), deflate=True, no_new_id=True)

doc = pymupdf.open()
e = Sheet(doc, "SHED: ELECTRICAL LAYOUT", "E-01", "A", "INFORMATION", "20/05/2026", 25, (50, 75))
e.rect(0, 0, 3000, 2400, .8)
e.rect(100, 100, 2900, 2300, .8)
e.chain([0, 3000], 2900)
e.chain([0, 2400], -500, "v")
for X, Y, t in ((150, 1200, "S1 double socket, 300 above floor"), (2850, 1200, "S2 double socket"), (1500, 1250, "L1 batten light")):
    e.text(X, Y, t, 6)
e.text(1500, 3900, "ELECTRICAL LAYOUT", 9)
e.text(1500, 4400, "Outline from S-01 Rev A.", 7)
doc.save(os.path.join(HERE, "ogg-shed-E-01.pdf"), deflate=True, no_new_id=True)
print(HERE, sorted(os.listdir(HERE)))
