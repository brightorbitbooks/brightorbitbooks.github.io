"""Separate check of the holiday printables. Shares no code with make_holiday.py.

  py site/tools/holiday/verify_holiday.py

Word searches: 13 x 13 A-Z; every listed word exactly once over all eight directions, at its recorded place, running
only across, down or diagonally down to the right; the answer page's written positions agree; no blocked word anywhere in
the grid (list read from products/13-*/src/verify.py, plus HATE and BUTT).
Cryptogram: one code letter per real letter, none for itself; the code decodes to the saying; hints and key agree.
New content: no theme shares more than 4 words with a Winter pack theme; the saying is not one of the pack's.
PDFs: two US Letter pages; page 1 and 2 carry the same letter grid as the data; no text smaller than 18 point.
"""
import ast
import json
import math
import re
import sys
from pathlib import Path

from pypdf import PdfReader

SITE = Path(__file__).resolve().parents[2]
ROOT = SITE.parent
DATA = SITE / "data" / "printables-holiday.json"
VEC = {"E": (0, 1), "W": (0, -1), "S": (1, 0), "N": (-1, 0), "SE": (1, 1), "NW": (-1, -1), "NE": (-1, 1), "SW": (1, -1)}
SAID = {"across, left to right": "E", "down": "S", "diagonally down to the right": "SE"}


def assigned(path, name):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("%s not found in %s" % (name, path))


BLOCK = set(assigned(next(ROOT.glob("products/13-*/src/verify.py")), "BLOCK")) | {"HATE", "BUTT"}
PACK = ROOT / "products" / "22-winter-printable-pack" / "src" / "content.py"
PACK_THEMES = assigned(PACK, "WORD_SEARCH")
PACK_SAYINGS = assigned(PACK, "PROVERBS")


def letters(s):
    return re.sub(r"[^A-Z]", "", s.upper())


def lines(grid):
    n = len(grid)
    for name, (dr, dc) in VEC.items():
        for r in range(n):
            for c in range(n):
                if 0 <= r - dr < n and 0 <= c - dc < n:
                    continue
                cells, y, x = [], r, c
                while 0 <= y < n and 0 <= x < n:
                    cells.append((y, x))
                    y, x = y + dr, x + dc
                yield name, "".join(grid[y][x] for y, x in cells), cells


def hits(all_lines, word):
    return [(d, cells[i]) for d, s, cells in all_lines for i in range(len(s)) if s.startswith(word, i)]


def check_wordsearch(x, err):
    grid, places = x["data"]["grid"], x["data"]["places"]
    if len(grid) != 13 or any(not re.fullmatch("[A-Z]{13}", row) for row in grid):
        err("grid is not 13 x 13 A-Z")
        return ""
    listed = x["details"][0]["ul"]
    if sorted(listed) != sorted(p["word"] for p in places) or len(set(listed)) != len(listed):
        err("word list and placements differ")
    scan = list(lines(grid))
    for p in places:
        key = letters(p["word"])
        found = hits(scan, key)
        if key == key[::-1]:
            err(key + " is a palindrome")
        if found != [(p["dir"], (p["row"] - 1, p["col"] - 1))]:
            err("%s: recorded %s row %d col %d, found %s" % (key, p["dir"], p["row"], p["col"], found))
        if p["dir"] not in ("E", "S", "SE"):
            err(key + " does not read forward, across, down or diagonally down")
    slanted = sum(p["dir"] == "SE" for p in places)
    if not 1 <= slanted <= len(places) // 3:
        err("page says 'a few diagonals' but %d of %d words are diagonal" % (slanted, len(places)))
    for bad in BLOCK:
        for hit in hits(scan, bad):
            err("blocked word %s in the grid at %s" % (bad, hit))
    said = {}
    for text in x["answer"]["details"][0]["ul"]:
        m = re.fullmatch(r"(.+): starts in row (\d+), column (\d+), and reads (.+)\.", text)
        said[m.group(1)] = (int(m.group(2)), int(m.group(3)), SAID[m.group(4)])
    if said != {p["word"]: (p["row"], p["col"], p["dir"]) for p in places}:
        err("answer page positions differ from the grid")
    for title, words in PACK_THEMES:
        shared = {letters(w) for w in words} & {letters(w) for w in listed}
        if len(shared) > 4:
            err("shares %d words with the pack theme %s" % (len(shared), title))
    return "".join(grid)


def check_cryptogram(x, err):
    d = x["data"]
    cipher, plain = d["cipher"], d["plain"]
    fwd = {}
    for c, p in zip(cipher, plain):
        if c.isalpha() != p.isalpha() or (not c.isalpha() and c != p):
            err("code and saying have a different shape")
        elif c.isalpha() and (fwd.setdefault(c, p) != p or c == p):
            err("code letter %s is not a fair substitution" % c)
    if len(cipher) != len(plain) or len(set(fwd.values())) != len(fwd):
        err("the key is not one to one")
    if "".join(fwd.get(c, c) for c in cipher) != plain or x["answer"]["lead"] != plain:
        err("decoded saying differs")
    if sorted("%s = %s" % kv for kv in fwd.items()) != sorted(x["answer"]["details"][0]["ul"]):
        err("answer key list differs")
    if not d["hints"] or any(fwd.get(h["cipher"]) != h["plain"] for h in d["hints"]):
        err("a hint is wrong")
    if plain in PACK_SAYINGS:
        err("saying is already in the Winter pack")
    for word in re.sub(r"[^A-Z ]", "", cipher).split():
        if any(b in word or b in word[::-1] for b in BLOCK):
            err("code word %s spells a blocked word" % word)


def check_pdf(x, grid, err):
    reader = PdfReader(str(SITE / "static" / "printables" / x["pdf"]))
    if len(reader.pages) != x["pdf_pages"] or len(reader.pages) != 2:
        err("PDF page count")
    smallest = 999.0
    for i, page in enumerate(reader.pages, 1):
        box = page.mediabox
        if (round(float(box.width)), round(float(box.height))) != (612, 792):
            err("page %d is not US Letter" % i)

        def seen(text, cm, tm, font, size):
            nonlocal smallest
            if text.strip():
                a = tm[0] * cm[0] + tm[1] * cm[2]
                b = tm[0] * cm[1] + tm[1] * cm[3]
                smallest = min(smallest, size * math.hypot(a, b))

        flat = re.sub(r"\s", "", page.extract_text(visitor_text=seen))
        if grid and grid not in flat:
            err("page %d of the PDF does not carry the grid in the data" % i)
    if smallest < 17.95:
        err("smallest PDF text is %.1f point" % smallest)
    return smallest


def main():
    items = json.loads(DATA.read_text(encoding="utf-8"))["printables"]
    failures = []
    for x in items:
        def err(msg, slug=x["slug"]):
            failures.append("%s: %s" % (slug, msg))
        grid = ""
        if x["category"] == "wordsearch":
            grid = check_wordsearch(x, err)
        elif x["category"] == "cryptogram":
            check_cryptogram(x, err)
        else:
            err("no checker for this kind")
        small = check_pdf(x, grid, err)
        print("%s: checked (%s); smallest PDF text %.1f pt" % (x["slug"], x["category"], small))
    for f in failures:
        print("FAIL", f)
    print("RESULT:", "PASS" if not failures else "FAIL (%d)" % len(failures), "-", len(items), "holiday printables")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
