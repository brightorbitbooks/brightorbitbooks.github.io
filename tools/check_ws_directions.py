"""Check every word-search direction claim on the site against the real grids, by code (stdlib; pypdf optional).

  py site/tools/check_ws_directions.py

For every word-search printable in data/printables.json:
  * finds each listed word in that page's grid (all 8 directions; each word must occur exactly once),
  * records the directions really used, and whether any word reads backwards or diagonally,
  * checks the grid is letter for letter the book's printed grid (book interior.html),
  * reads every direction claim in the page's text: printables.json fields (intro, description, alt text,
    answer page), the built pages in docs/ (visible text, meta tags, alt text, JSON-LD), the printable PDF,
    and llms.txt / llms-full.txt, then checks each claim against the grid,
  * checks every "WORD: starts in row R, column C, and reads <direction>." line on the answer page.
Book-level claims (product page, products.json, content/ pages, llms-full.txt) are checked against all 100
puzzles of the book, parsed from its printed interior.html.

Writes checks/ws-directions.json (page, claimed, actual, PASS/FAIL). Exit 1 if anything FAILs.
"""
import datetime
import html
import json
import os
import re
import sys
from collections import Counter
from html.parser import HTMLParser

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SITE)
DOCS = os.path.join(SITE, "docs")
OUT = os.path.join(SITE, "checks", "ws-directions.json")

# The book each printable comes from: its printed interior (read only).
BOOK_INTERIORS = {
    "large-print-word-search-birds": os.path.join(ROOT, "products", "04-large-print-word-search-birds", "interior.html"),
}

DIRS = {"E": (0, 1), "S": (1, 0), "SE": (1, 1), "NE": (-1, 1),
        "W": (0, -1), "N": (-1, 0), "NW": (-1, -1), "SW": (1, -1)}
ALL = set(DIRS)
BACKWARD = {"W", "N", "NW", "SW"}     # read right to left and/or bottom to top
DIAGONAL = {"SE", "NE", "NW", "SW"}
DIR_NAME = {"E": "across", "W": "backwards (right to left)", "S": "down", "N": "up",
            "SE": "diagonally down-right", "NE": "diagonally up-right",
            "NW": "diagonally up-left", "SW": "diagonally down-left"}
ORDER = ["E", "S", "SE", "NE", "W", "N", "NW", "SW"]
# the wording the answer pages use for one word's direction
PLACE_WORDS = {"across, left to right": "E", "down": "S", "diagonally down to the right": "SE",
               "diagonally up to the right": "NE", "backwards, right to left": "W", "up": "N",
               "diagonally up to the left": "NW", "diagonally down to the left": "SW"}
NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}


# ------------------------------------------------------------------ grids
def key(word):
    return re.sub(r"[^A-Z]", "", word.upper())


def locate(grid, word):
    """Every (row, col, dir) where word reads in grid, 0-based."""
    k = key(word)
    n, m = len(grid), len(grid[0])
    hits = []
    for r in range(n):
        for c in range(m):
            if grid[r][c] != k[0]:
                continue
            for d, (dr, dc) in DIRS.items():
                er, ec = r + dr * (len(k) - 1), c + dc * (len(k) - 1)
                if 0 <= er < n and 0 <= ec < m and all(grid[r + dr * i][c + dc * i] == k[i] for i in range(len(k))):
                    hits.append((r, c, d))
    return hits


def profile(grid, words):
    found, problems = {}, []
    for w in words:
        hits = locate(grid, w)
        if len(hits) != 1:
            problems.append("%s found %d times" % (w, len(hits)))
        if hits:
            found[w] = hits[0]
    counts = Counter(h[2] for h in found.values())
    return dict(found=found, dirs=set(counts), counts=counts, problems=problems)


def describe(dirs, counts=None):
    parts = []
    for d in ORDER:
        if d in dirs:
            parts.append(DIR_NAME[d] + (" x%d" % counts[d] if counts else ""))
    s = ", ".join(parts)
    s += "; backwards: %s; diagonal: %s" % ("yes" if dirs & BACKWARD else "no", "yes" if dirs & DIAGONAL else "no")
    return s


# ------------------------------------------------------------------ claims
SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+")
NEG_BACK = re.compile(r"\b(never|no|not|none|without)\b[^.;:]{0,25}\bbackwards?\b|\bforwards? only\b|\bonly forwards?\b"
                      r"|\breads? forwards?\b|\ball forwards?\b|\bforwards?, never\b", re.I)
COUNT = re.compile(r"\b(all |every one of the )?(two|three|four|five|six|seven|eight|[2-8]) directions\b", re.I)
ANY_DIR = re.compile(r"\b(all|any|every) directions?\b", re.I)
EVEN = re.compile(r"\bevenly\b", re.I)
TOKENS = [  # most specific first; matched spans are blanked so they are not read twice
    (re.compile(r"\bdiagonally (up|down) to the (right|left)\b", re.I), None),
    (re.compile(r"\bdiagonally up\b", re.I), {"NE", "NW"}),
    (re.compile(r"\bdiagonally down\b", re.I), {"SE", "SW"}),
    (re.compile(r"\bdiagonal(s|ly)?\b", re.I), DIAGONAL),
    (re.compile(r"\bbackwards?\b", re.I), BACKWARD),
    (re.compile(r"\bright to left\b", re.I), {"W"}),
    (re.compile(r"\bleft to right\b", re.I), {"E"}),
    (re.compile(r"\bacross\b", re.I), {"E"}),
    (re.compile(r"\b(up|upwards?)\b", re.I), {"N"}),
    (re.compile(r"\b(down|downwards?)\b", re.I), {"S"}),
]
SPECIFIC = {("up", "right"): {"NE"}, ("up", "left"): {"NW"}, ("down", "right"): {"SE"}, ("down", "left"): {"SW"}}
CONTEXT = re.compile(r"\b(words?|puzzles?|grids?|reads?|runs?|directions?)\b", re.I)
PLACEMENT = re.compile(r"^\s*(.+?): starts in row (\d+), column (\d+), and reads (.+?)\.?\s*$")


def sentences(text, semicolons=True):
    rx = SENT_SPLIT if semicolons else re.compile(r"(?<=[.!?])\s+|\n+")
    for s in rx.split(re.sub(r"[ \t\r\f\v]+", " ", text)):
        s = s.strip()
        if s:
            yield s


def parse_claim(s, need_context):
    """Direction claims in one sentence -> list of (label, test(prof) -> (ok, why)). Empty if none."""
    tests = []
    low = s
    if NEG_BACK.search(low):
        tests.append(("no backwards words", lambda p: (not (p["dirs"] & BACKWARD),
                                                      "backwards words: %s" % sorted(p["dirs"] & BACKWARD))))
        low = NEG_BACK.sub(" ", low)
    m = COUNT.search(low)
    if m:
        n = NUM.get(m.group(2).lower()) or int(m.group(2))
        tests.append(("%d directions" % n, lambda p, n=n: (len(p["dirs"]) == n, "uses %d" % len(p["dirs"]))))
        low = low[:m.start()] + " " + low[m.end():]
    elif ANY_DIR.search(low):
        tests.append(("all 8 directions", lambda p: (len(p["dirs"]) == 8, "uses %d" % len(p["dirs"]))))
    if EVEN.search(low):
        def even(p):
            c = [p["counts"].get(d, 0) for d in ALL]
            return min(c) > 0 and max(c) <= 2 * min(c), "counts %s" % dict(p["counts"])
        tests.append(("directions mixed evenly", even))
    toks = []
    for rx, dset in TOKENS:
        for mm in list(rx.finditer(low)):
            toks.append((mm.group(0), dset if dset is not None else SPECIFIC[(mm.group(1).lower(), mm.group(2).lower())]))
        low = rx.sub(lambda mm: " " * len(mm.group(0)), low)
    if toks and need_context and not CONTEXT.search(s):
        toks = []
    for word, dset in toks:
        tests.append(("uses '%s'" % word, lambda p, dset=dset, word=word: (
            bool(p["dirs"] & dset), "no word reads %s" % word)))
    if len(toks) >= 2 or (toks and re.search(r"\bonly\b", s, re.I)):
        union = set().union(*(d for _, d in toks))
        if not NEG_BACK.search(s) and re.search(r"\bbackwards?\b", s, re.I):
            union |= BACKWARD
        tests.append(("no other directions than listed", lambda p, union=union: (
            p["dirs"] <= union, "also uses %s" % [DIR_NAME[d] for d in ORDER if d in p["dirs"] - union])))
    if not tests:
        return []
    return tests


def check_text(text, prof, source, need_context=False, results=None):
    """Append one result per sentence holding a direction claim."""
    results = [] if results is None else results
    for s in sentences(text):
        if PLACEMENT.match(s):
            continue
        tests = parse_claim(s, need_context)
        if not tests:
            continue
        fails = []
        for label, t in tests:
            ok, why = t(prof)
            if not ok:
                fails.append("%s: %s" % (label, why))
        results.append(dict(source=source, text=s, tests=[l for l, _ in tests],
                            result="FAIL" if fails else "PASS", why=fails))
    return results


def check_placements(lines, prof, grid, source):
    out = []
    for line in lines:
        m = PLACEMENT.match(line)
        if not m:
            continue
        w, r, c, phrase = m.group(1), int(m.group(2)) - 1, int(m.group(3)) - 1, m.group(4).strip()
        d = PLACE_WORDS.get(phrase)
        hit = prof["found"].get(w) or (locate(grid, w)[:1] or [None])[0]
        ok = d is not None and hit == (r, c, d)
        out.append(dict(source=source, text=line, result="PASS" if ok else "FAIL",
                        why=[] if ok else ["grid has %s at row %s, column %s reading %s" % (
                            w, hit[0] + 1, hit[1] + 1, DIR_NAME[hit[2]]) if hit else "%s not in grid" % w]))
    return out


# ------------------------------------------------------------------ text sources
class Text(HTMLParser):
    """Visible text chunks (block by block) plus meta/alt/JSON-LD strings."""
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "div", "td", "th", "dt", "dd", "figcaption", "title", "br", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chunks, self.attrs, self.jsonld = [], [], []
        self.cur, self._skip, self._ld = [], 0, None

    def flush(self):
        t = " ".join("".join(self.cur).split())
        if t:
            self.chunks.append(t)
        self.cur = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.BLOCK:
            self.flush()
        if tag == "meta" and (a.get("name") or a.get("property", "")) in (
                "description", "og:description", "og:title", "og:image:alt", "twitter:description", "twitter:title",
                "twitter:image:alt"):
            self.attrs.append(a.get("content", ""))
        if tag == "img" and a.get("alt"):
            self.attrs.append(a["alt"])
        if tag == "script" and a.get("type") == "application/ld+json":
            self._ld = []
        elif tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self.flush()
        if tag == "script" and self._ld is not None:
            try:
                def strings(n):
                    if isinstance(n, str):
                        yield n
                    elif isinstance(n, dict):
                        for v in n.values():
                            yield from strings(v)
                    elif isinstance(n, list):
                        for v in n:
                            yield from strings(v)
                self.jsonld += [s for s in strings(json.loads("".join(self._ld))) if " " in s]
            except ValueError:
                pass
            self._ld = None
        elif tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)
        elif not self._skip:
            self.cur.append(data)

    def all(self):
        self.flush()
        return [("text", c) for c in self.chunks] + [("attr", a) for a in self.attrs] + [("json-ld", j) for j in self.jsonld]


def html_strings(path):
    p = Text()
    with open(path, encoding="utf-8") as f:
        p.feed(f.read())
    return p.all()


def pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return None
    return " ".join((pg.extract_text() or "") for pg in PdfReader(path).pages)


def json_strings(node, skip=("data",)):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k in skip:
                continue
            if k == "ul" and node.get("h") == "Words to find":
                continue
            yield from json_strings(v, skip)
    elif isinstance(node, list):
        for v in node:
            yield from json_strings(v, skip)


# ------------------------------------------------------------------ the book
def book_puzzles(interior):
    s = open(interior, encoding="utf-8").read()
    out = []
    for m in re.finditer(r'<div class="pnum">Puzzle (\d+) &middot; Level (\d+)[^<]*</div><h2 class="ptitle">([^<]*)</h2>', s):
        end_svg = s.index("</svg>", m.end())
        letters = re.findall(r'dominant-baseline="central">([A-Z])</text>', s[m.end():end_svg])
        n = int(round(len(letters) ** 0.5))
        assert n * n == len(letters), "puzzle %s: %d letters" % (m.group(1), len(letters))
        grid = ["".join(letters[i * n:(i + 1) * n]) for i in range(n)]
        end = s.index('<div class="folio">', end_svg)
        words = [html.unescape(w) for w in re.findall(r'<span class="box"></span>([^<]+)</div>', s[end_svg:end])]
        prof = profile(grid, words)
        out.append(dict(n=int(m.group(1)), level=int(m.group(2)), title=html.unescape(m.group(3)), grid=grid,
                        words=words, prof=prof))
    out.sort(key=lambda x: x["n"])
    return out


def book_claims(text, puzzles, source, need_context=True):
    """Claims about the whole book. Phrases about puzzle ranges and levels are checked puzzle by puzzle."""
    res = []
    union = set().union(*(p["prof"]["dirs"] for p in puzzles))
    book_prof = dict(dirs=union, counts=sum((p["prof"]["counts"] for p in puzzles), Counter()), found={})
    levels = sorted({p["level"] for p in puzzles})
    for s in sentences(text, semicolons=False):  # "first 20 ...; later puzzles ..." is one claim
        tests = []
        first_n = 0
        m = re.search(r"\bfirst (\d+) puzzles have no backwards words\b", s, re.I)
        if m:
            first_n = int(m.group(1))
            bad = [p["n"] for p in puzzles if p["n"] <= first_n and p["prof"]["dirs"] & BACKWARD]
            tests.append(("puzzles 1-%d have no backwards words" % first_n, not bad, "backwards in %s" % bad))
        m = re.search(r"\blater puzzles use all eight directions\b", s, re.I)
        if m:
            bad = [p["n"] for p in puzzles if p["n"] > first_n and len(p["prof"]["dirs"]) < 8]
            tests.append(("every puzzle after %d uses all 8 directions" % first_n, not bad,
                          "%d of %d later puzzles use fewer than 8 (e.g. %s)" % (
                              len(bad), len([p for p in puzzles if p["n"] > first_n]), bad[:6])))
        m = re.search(r"\bpuzzles (\d+) to (\d+) use all eight directions between them\b", s, re.I)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            u = set().union(*(p["prof"]["dirs"] for p in puzzles if a <= p["n"] <= b))
            tests.append(("puzzles %d-%d together use all 8 directions" % (a, b), len(u) == 8, "together use %d" % len(u)))
        m = re.search(r"\bfrom puzzle (\d+) on, backwards and diagonal words turn up more often at each level\b", s, re.I)
        if m:
            start = next(p["level"] for p in puzzles if p["n"] == int(m.group(1)))
            st = []
            for lv in levels:
                ps = [p for p in puzzles if p["level"] == lv]
                words = sum(len(p["words"]) for p in ps)
                back = sum(c for p in ps for d, c in p["prof"]["counts"].items() if d in BACKWARD)
                diag = sum(c for p in ps for d, c in p["prof"]["counts"].items() if d in DIAGONAL)
                st.append((lv, back, diag, back / words, diag / words))
            before = [x for x in st if x[0] < start]
            after = [x for x in st if x[0] >= start]
            # backwards words start at that puzzle's level; the share of backwards words and the share of
            # diagonal words each rise at every level
            ok = (all(x[1] == 0 for x in before) and after[0][1] > 0 and after[0][2] > 0
                  and all(a[3] < b[3] and a[4] < b[4] for a, b in zip(st, st[1:])))
            tests.append(("backwards/diagonal start at puzzle %s and rise every level" % m.group(1), ok,
                          "per level (level, backwards, diagonal, share back, share diag): %s" % [
                              (a, b, c, round(d, 3), round(e, 3)) for a, b, c, d, e in st]))
        generic = [] if tests else parse_claim(s, need_context)
        for label, t in generic:
            ok, why = t(book_prof)
            tests.append((label + " (whole book)", ok, why))
        if tests:
            fails = ["%s: %s" % (l, w) for l, ok, w in tests if not ok]
            res.append(dict(source=source, text=s, tests=[l for l, _, _ in tests],
                            result="FAIL" if fails else "PASS", why=fails))
    return res


# ------------------------------------------------------------------ main
def main():
    printables = []         # book puzzles, then the holiday puzzles (no book, so no book comparison)
    for name in ("printables.json", "printables-holiday.json"):
        if os.path.exists(os.path.join(SITE, "data", name)):
            with open(os.path.join(SITE, "data", name), encoding="utf-8") as f:
                printables += json.load(f)["printables"]
    with open(os.path.join(SITE, "data", "products.json"), encoding="utf-8") as f:
        products = {p["slug"]: p for p in json.load(f)["products"]}
    books = {slug: book_puzzles(path) for slug, path in BOOK_INTERIORS.items() if os.path.exists(path)}

    llms = {}
    for name in ("llms.txt", "llms-full.txt"):
        p = os.path.join(DOCS, name)
        if os.path.exists(p):
            llms[name] = open(p, encoding="utf-8").read().splitlines()

    pages, notes = [], []
    ws = [x for x in printables if x["category"] == "wordsearch"]
    claimed_files = set()
    for x in ws:
        slug = x["slug"]
        grid = x["data"]["grid"]
        words = next(d["ul"] for d in x["details"] if d.get("h") == "Words to find")
        prof = profile(grid, words)
        claims, problems = [], list(prof["problems"])
        # the recorded places must agree with what the code finds
        for pl in x["data"].get("places", []):
            hit = prof["found"].get(pl["word"])
            if hit != (pl["row"] - 1, pl["col"] - 1, pl["dir"]):
                problems.append("data.places disagrees for %s" % pl["word"])
        # the grid must be the book's printed grid
        bk = books.get(x["book"]["slug"]) if "book" in x else None
        if "book" not in x:
            pass
        elif bk:
            src = next((p for p in bk if p["n"] == x["data"]["puzzle"]), None)
            if not src or src["grid"] != grid or sorted(src["words"]) != sorted(words):
                problems.append("grid or word list differs from book puzzle %s" % x["data"]["puzzle"])
        else:
            notes.append("%s: book interior not found, grid not compared with the book" % slug)
        # 1. data/printables.json
        for s in json_strings(x):
            check_text(s, prof, "data/printables.json", results=claims)
        claims += check_placements(x["answer"]["details"][0]["ul"], prof, grid, "data/printables.json answer list")
        # 2. built pages
        for sub in ("", "answers/"):
            path = os.path.join(DOCS, "printables", slug, *([sub.strip("/")] if sub else []), "index.html")
            rel = "docs/printables/%s/%sindex.html" % (slug, sub)
            if not os.path.exists(path):
                problems.append("%s not built" % rel)
                continue
            claimed_files.add(os.path.normpath(path))
            for kind, s in html_strings(path):
                check_text(s, prof, "%s (%s)" % (rel, kind), results=claims)
                claims += check_placements([s], prof, grid, "%s (%s)" % (rel, kind))
        # 3. the printable PDF
        pdf = os.path.join(SITE, "static", "printables", x["pdf"])
        t = pdf_text(pdf) if os.path.exists(pdf) else None
        if t is None:
            notes.append("%s: PDF text not checked (missing file or no pypdf)" % slug)
        else:
            # PDF text wraps mid-sentence: join the lines so a sentence is read whole
            check_text(" ".join(t.split()), prof, "static/printables/%s" % x["pdf"], results=claims)
        # 4. llms text
        for name, lines in llms.items():
            for ln in lines:
                if slug in ln or x["title"] in ln:
                    check_text(ln, prof, "docs/%s" % name, results=claims)
        fails = [c for c in claims if c["result"] == "FAIL"]
        claimed = sorted({c["text"] for c in claims if not PLACEMENT.match(c["text"])})
        pages.append(dict(
            page="printables/%s/" % slug, puzzle=x["data"].get("puzzle"), words=len(words),
            claimed=claimed, actual=describe(prof["dirs"], prof["counts"]),
            actual_dirs=[d for d in ORDER if d in prof["dirs"]],
            backwards=bool(prof["dirs"] & BACKWARD), diagonal=bool(prof["dirs"] & DIAGONAL),
            placements_checked=sum(1 for c in claims if PLACEMENT.match(c["text"])),
            problems=problems, claims=claims,
            result="FAIL" if fails or problems else "PASS"))

    # book-level claims: product pages for the word-search books, content/ pages, llms-full.txt
    book_rows = []
    for bslug, puzzles in books.items():
        if bslug not in products:
            continue
        claims = []
        for s in json_strings(products[bslug], skip=()):
            claims += book_claims(s, puzzles, "data/products.json (%s)" % bslug)
        path = os.path.join(DOCS, "products", bslug, "index.html")
        if os.path.exists(path):
            claimed_files.add(os.path.normpath(path))
            for kind, s in html_strings(path):
                claims += book_claims(s, puzzles, "docs/products/%s/index.html (%s)" % (bslug, kind))
        for name, lines in llms.items():
            title = products[bslug]["title"]
            sect = False
            for ln in lines:
                if ln.startswith("#"):
                    sect = title in ln or bslug in ln
                if sect or bslug in ln:
                    claims += book_claims(ln, puzzles, "docs/%s" % name)
        # other pages that talk about word searches
        for base in (os.path.join(SITE, "content"), os.path.join(SITE, "static")):
            for dp, _, fns in os.walk(base):
                for fn in fns:
                    if fn.endswith(".html"):
                        for kind, s in html_strings(os.path.join(dp, fn)):
                            if re.search(r"word ?search", s, re.I) or re.search(r"word ?search", fn, re.I):
                                claims += book_claims(s, puzzles, "%s (%s)" % (os.path.relpath(os.path.join(dp, fn), SITE).replace("\\", "/"), kind))
        lv = {}
        for p in puzzles:
            lv.setdefault(p["level"], set()).update(p["prof"]["dirs"])
        problems = ["puzzle %d: %s" % (p["n"], pr) for p in puzzles for pr in p["prof"]["problems"]]
        all8 = sum(1 for p in puzzles if len(p["prof"]["dirs"]) == 8)
        fails = [c for c in claims if c["result"] == "FAIL"]
        book_rows.append(dict(
            page="products/%s/" % bslug, puzzles=len(puzzles),
            claimed=sorted({c["text"] for c in claims}),
            actual="; ".join("level %d (puzzles %d-%d): %d directions%s" % (
                l, min(p["n"] for p in puzzles if p["level"] == l), max(p["n"] for p in puzzles if p["level"] == l),
                len(d), ", no backwards" if not d & BACKWARD else "") for l, d in sorted(lv.items()))
            + "; puzzles that use all 8 on their own: %d of %d" % (all8, len(puzzles)),
            problems=problems, claims=claims, result="FAIL" if fails or problems else "PASS"))

    # any other built page that makes a word-search direction claim gets listed for review
    review = []
    for dp, _, fns in os.walk(DOCS):
        for fn in fns:
            path = os.path.normpath(os.path.join(dp, fn))
            if not fn.endswith(".html") or path in claimed_files:
                continue
            for kind, s in html_strings(path):
                for c in check_text(s, dict(dirs=ALL, counts=Counter({d: 1 for d in ALL}), found={}), "", need_context=True):
                    if re.search(r"word ?search|words? (read|run)", s, re.I):
                        review.append(dict(source=os.path.relpath(path, SITE).replace("\\", "/"), text=c["text"]))

    ok = all(p["result"] == "PASS" for p in pages + book_rows) and not review
    report = dict(
        generated=datetime.date.today().isoformat(),
        tool="site/tools/check_ws_directions.py",
        summary=dict(pages_checked=len(pages), book_pages_checked=len(book_rows),
                     claims_checked=sum(len(p["claims"]) for p in pages + book_rows),
                     fails=[p["page"] for p in pages + book_rows if p["result"] == "FAIL"],
                     result="PASS" if ok else "FAIL"),
        table=[dict(page=p["page"], claimed=p["claimed"], actual=p["actual"], result=p["result"]) for p in pages + book_rows],
        pages=pages, book=book_rows, other_pages_to_review=review, notes=notes)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
        f.write("\n")

    for p in pages + book_rows:
        print("%-4s %s" % (p["result"], p["page"]))
        print("     actual : %s" % p["actual"])
        for c in p["claims"]:
            if c["result"] == "FAIL":
                print("     FAIL   [%s] %s\n            -> %s" % (c["source"], c["text"][:140], "; ".join(c["why"])))
        for pr in p["problems"]:
            print("     PROBLEM %s" % pr)
    for r in review:
        print("REVIEW %s: %s" % (r["source"], r["text"][:140]))
    for n in notes:
        print("NOTE ", n)
    print("Pages: %d word-search printables, %d book page(s); claims checked: %d" % (
        len(pages), len(book_rows), report["summary"]["claims_checked"]))
    print("RESULT:", report["summary"]["result"])
    print("Wrote", os.path.relpath(OUT, ROOT))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
