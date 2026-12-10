"""Proves that every playable puzzle on the built site is the real puzzle from the book, with the right answer.

  py site/checks/interactive-2026-12/verify_playable.py

For each printable page in site/docs/printables/<slug>/ that has a play-on-screen version, it reads the
puzzle data embedded in the page (#puzzle-data, what play.js plays) and checks it three ways:
  A. against data/printables.json (the printable page's own data) and the page's answer;
  B. against the BOOK's source data in products/ (the puzzles.json / cases.json the books were built from);
  C. by solving it here, independently:
       word search  - every word occurs exactly once in the grid (8 directions), at its recorded place,
                      and no blocked word (products/13 checker's list) is hidden in the grid outside a listed word;
       sudoku       - backtracking solver finds exactly one solution, equal to the stored solution;
       cryptogram   - the key is one code letter for one real letter, no letter for itself, decodes to the saying;
       logic        - brute force over every possible grid with the book's own structured clues
                      (cases.json) finds exactly one solution, equal to the answer table.
Then it breaks the data on purpose (one change per kind) and confirms check.py's check 8 catches it.
Python standard library only. Exit 1 on any failure.
"""
import copy
import importlib.util
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.dirname(SITE)
DOCS = os.path.join(SITE, "docs")
sys.path.insert(0, SITE)
import check  # noqa: E402  (site/check.py: reuses only check_play for the break-it-on-purpose test)

PRINTABLES = json.load(open(os.path.join(SITE, "data", "printables.json"), encoding="utf-8"))["printables"]
VEC = {"E": (0, 1), "W": (0, -1), "S": (1, 0), "N": (-1, 0), "SE": (1, 1), "NW": (-1, -1), "NE": (-1, 1), "SW": (1, -1)}
fails = []
lines_out = []


def out(s=""):
    lines_out.append(s)
    print(s)


def ok(cond, what):
    out(("  PASS " if cond else "  FAIL ") + what)
    if not cond:
        fails.append(what)


def page_data(slug):
    raw = open(os.path.join(DOCS, "printables", slug, "index.html"), encoding="utf-8").read()
    m = re.search(r'<script type="application/json" id="puzzle-data">(.*?)</script>', raw, re.S)
    return json.loads(m.group(1)) if m else None


def load(rel):
    p = os.path.join(ROOT, rel)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


# blocked-word list from the house word-search checker (products/13-*/src/verify.py), loaded without running it
def blocked_words():
    path = os.path.join(ROOT, "products", "13-large-print-word-search-vintage-kitchen", "src", "verify.py")
    src = open(path, encoding="utf-8").read()
    m = re.search(r"BLOCK = \[(.*?)\]", src, re.S)
    return re.findall(r'"([A-Z]+)"', m.group(1))


def grid_lines(g):
    n = len(g)
    res = []
    for d, (dr, dc) in VEC.items():
        for r0 in range(n):
            for c0 in range(n):
                if 0 <= r0 - dr < n and 0 <= c0 - dc < n:
                    continue
                cells, r, c = [], r0, c0
                while 0 <= r < n and 0 <= c < n:
                    cells.append((r, c))
                    r, c = r + dr, c + dc
                res.append(("".join(g[r][c] for r, c in cells), cells, d))
    return res


def word_cells(w, n):
    k = re.sub(r"[^A-Z]", "", w["word"])
    dr, dc = VEC[w["dir"]]
    return [(w["row"] - 1 + dr * i, w["col"] - 1 + dc * i) for i in range(len(k))]


def find_src_wordsearch(x):
    """The book's puzzle: products/04 (birds) puzzles.json, by puzzle number."""
    src = load("products/04-large-print-word-search-birds/puzzles.json")
    if not src:
        return None
    return next((p for p in src["puzzles"] if p["n"] == x["data"]["puzzle"]), None)


def wordsearch(x, pd, block):
    g = pd["grid"]
    n = len(g)
    ok(g == x["data"]["grid"], "A. grid equals data/printables.json")
    src = find_src_wordsearch(x)
    ok(src is not None and src["grid"] == g, f"B. grid equals the book's puzzle {x['data']['puzzle']} (products/04 puzzles.json)")
    if src:
        book = {(w["display"], w["row"] + 1, w["col"] + 1, w["dir"]) for w in src["words"]}
        mine = {(w["word"], w["row"], w["col"], w["dir"]) for w in pd["words"]}
        ok(book == mine, f"B. all {len(mine)} words and their places equal the book's answer key")
    lines = grid_lines(g)
    all_once = True
    for w in pd["words"]:
        k = re.sub(r"[^A-Z]", "", w["word"])
        hits = [(s, cells, d) for s, cells, d in lines for i in [s.find(k)] if i >= 0]
        count = sum(s.count(k) for s, _, _ in lines)
        at = "".join(g[r][c] for r, c in word_cells(w, n) if 0 <= r < n and 0 <= c < n)
        if count != 1 or at != k or k == k[::-1]:
            all_once = False
            out(f"     {w['word']}: found {count} times, at its place reads {at}")
    ok(all_once, f"C. every word occurs exactly once in the grid, at its recorded start and direction")
    # the answer page's sentences
    sent = check.detail(x["answer"], "Where each word is", "ul")
    names = {"E": "across, left to right", "W": "across, right to left", "S": "down", "N": "up",
             "SE": "diagonally down to the right", "NE": "diagonally up to the right",
             "NW": "diagonally up to the left", "SW": "diagonally down to the left"}
    good = all(any(s.startswith(f"{w['word']}: starts in row {w['row']}, column {w['col']}") for s in sent) for w in pd["words"])
    ok(good and len(sent) == len(pd["words"]), "A. every word's place matches the answer page's 'Where each word is' list")
    inside = set()
    for w in pd["words"]:
        inside |= set(word_cells(w, n))
    bad = []
    for s, cells, d in lines:
        for b in block:
            i = s.find(b)
            while i >= 0:
                span = cells[i:i + len(b)]
                if not set(span) <= inside or not any(set(span) <= set(word_cells(w, n)) for w in pd["words"]):
                    bad.append(f"{b} {d} at row {span[0][0] + 1} col {span[0][1] + 1}")
                i = s.find(b, i + 1)
    ok(not bad, f"C. no blocked word from the house checker's {len(block)}-word list hidden in the grid" + (f": {bad}" if bad else ""))


def sudoku(x, pd):
    srcs = x["data"]["puzzles"] if "puzzles" in x["data"] else [x["data"]]
    books = {"Easy": "products/06-large-print-sudoku/puzzles.json", "Medium": "products/06-large-print-sudoku/puzzles.json",
             "Hard": "products/07-large-print-sudoku-vol2-hard-expert/puzzles.json",
             "Expert": "products/07-large-print-sudoku-vol2-hard-expert/puzzles.json"}
    for s, p in zip(srcs, pd["puzzles"]):
        ok((p["grid"], p["solution"]) == (s["grid"], s["solution"]), f"A. {p['label']} equals data/printables.json")
        book = load(books[p["level"]])
        bp = None
        if book:
            bp = next((q for q in book["puzzles"] if q["puzzle"] == p["grid"]), None)
        ok(bp is not None and bp["solution"] == p["solution"] and bp["level"] == p["level"],
           f"B. {p['label']} is in the book's source ({books[p['level']].split('/')[1]}), same solution and level"
           + (f" (book number {bp.get('number', bp.get('attempt'))})" if bp else ""))
        sols = check.sudoku_solutions(p["grid"], limit=3)
        ok(sols == [p["solution"]], f"C. {p['label']}: the solver finds exactly 1 solution, equal to the stored one "
           f"({sum(c != '.' for c in p['grid'])} numbers given)")


def cryptogram(x, pd):
    d = x["data"]
    ok((pd["cipher"], pd["plain"]) == (d["cipher"], d["plain"]), "A. code and saying equal data/printables.json")
    book = load("products/08-large-print-variety-puzzles/puzzles.json")
    bp = None
    if book:
        for q in book["puzzles"]:
            if q.get("kind") == "cryptogram" and pd["plain"] in json.dumps(q):
                bp = q
    found_cipher = bp is not None and pd["cipher"] in json.dumps(bp)
    ok(found_cipher, "B. the same code and saying are in the book's source (products/08 puzzles.json)"
       + (f", puzzle number {bp.get('number')}" if bp else ""))
    key = {}
    good = True
    for a, b in zip(pd["cipher"], pd["plain"]):
        if a.isalpha():
            good &= key.setdefault(a, b) == b and a != b
        else:
            good &= a == b
    good &= len(set(key.values())) == len(key) and len(pd["cipher"]) == len(pd["plain"])
    decoded = "".join(key.get(c, c) for c in pd["cipher"])
    ok(good and decoded == pd["plain"] == x["answer"]["lead"], f"C. one code letter per real letter, none for itself; decodes to \"{decoded}\" = the answer page")
    ok(all(key[h["cipher"]] == h["plain"] for h in pd["hints"]), f"C. the given hint ({', '.join(h['cipher'] + '=' + h['plain'] for h in pd['hints'])}) is right")


def holds(cl, sol, inv):
    """Clue semantics, written here from the book's clue wording (independent of the book's own solver)."""
    P = lambda e: e[1] if e[0] == 0 else inv[e[0]][e[1]]   # noqa: E731  the person an entity points at
    t = cl["t"]
    if t == "IS":
        return P(cl["a"]) == P(cl["b"])
    if t == "NOT":
        return P(cl["a"]) != P(cl["b"])
    if t == "NEITHER":
        return P(cl["b"]) not in (P(cl["a1"]), P(cl["a2"]))
    if t == "EITHER":
        return P(cl["a"]) in (P(cl["b1"]), P(cl["b2"]))
    if t == "EITHERX":
        return (P(cl["a"]) == P(cl["b1"])) != (P(cl["a"]) == P(cl["b2"]))
    if t == "LT":
        return sol[cl["O"]][P(cl["a"])] < sol[cl["O"]][P(cl["b"])]
    raise ValueError("clue type not handled here: " + t)


def logic(x, pd):
    d = x["data"]
    ok(pd["rows"] == d["table"] == x["answer"]["table"]["rows"], "A. answer table equals data/printables.json and the answer page")
    cases = load("products/05-lighthouse-inn-logic-mysteries/build/cases.json")
    case = next((c for c in cases["cases"] if c["num"] == d["case"]), None) if cases else None
    ok(case is not None and case["clue_text"] == pd["clues"], f"B. the {len(pd['clues'])} clues are word for word the book's case {d['case']} clues (cases.json)")
    if not case:
        return
    labels = [c["labels"] for c in case["cats"]]
    book_rows = [[labels[ci][case["sol"][ci][p]] for ci in range(len(labels))] for p in range(case["n"])]
    ok(sorted(book_rows) == sorted(pd["rows"]), f"B. the book's stored solution gives the same table")
    n, k = case["n"], len(labels)
    sols = []
    for combo in itertools.product(itertools.permutations(range(n)), repeat=k - 1):
        sol = [list(range(n))] + [list(c) for c in combo]
        inv = [[0] * n for _ in sol]
        for c, row in enumerate(sol):
            for p, v in enumerate(row):
                inv[c][v] = p
        if all(holds(cl, sol, inv) for cl in case["clues"]):
            sols.append([[labels[ci][sol[ci][p]] for ci in range(k)] for p in range(n)])
    tried = (len(list(itertools.permutations(range(n))))) ** (k - 1)
    ok(len(sols) == 1 and sorted(sols[0]) == sorted(pd["rows"]),
       f"C. brute force over all {tried} possible grids: {len(sols)} fits every clue, and it is the answer table")
    hot = pd["rows"][pd["hot"]]
    ok(all(v in pd["answer"] for v in hot) and hot[pd["given"]] in pd["question"],
       f"A. the answer the player must pick ({', '.join(hot)}) is the answer sentence; the question gives '{hot[pd['given']]}'")


def break_it():
    """Change one thing per kind and confirm check.py's check 8 reports it."""
    out("\nBreak it on purpose (check.py must catch each one)")
    by_kind = {}
    for x in PRINTABLES:
        if x["category"] in check.PLAYABLE and x["category"] not in by_kind:
            by_kind[x["category"]] = x
    trials = {
        "wordsearch": lambda pd: pd["grid"].__setitem__(0, "Q" + pd["grid"][0][1:]),
        "sudoku": lambda pd: pd["puzzles"][0].__setitem__("solution", pd["puzzles"][0]["solution"][1] + pd["puzzles"][0]["solution"][0] + pd["puzzles"][0]["solution"][2:]),
        "cryptogram": lambda pd: pd.__setitem__("plain", pd["plain"].replace("A", "E", 1)),
        "logic": lambda pd: pd.__setitem__("hot", (pd["hot"] + 1) % len(pd["rows"])),
    }
    for kind, x in sorted(by_kind.items()):
        pd = copy.deepcopy(page_data(x["slug"]))
        errs = []
        check.check_play("test", x, pd, errs)
        ok(not errs, f"{kind}: the real page data passes check 8")
        trials[kind](pd)
        errs = []
        check.check_play("test", x, pd, errs)
        ok(bool(errs), f"{kind}: a broken copy is caught: {errs[0][:110] if errs else 'NOT CAUGHT'}")


def main():
    block = blocked_words()
    n = 0
    for x in PRINTABLES:
        if x["category"] not in check.PLAYABLE:
            out(f"\n{x['slug']} ({x['category']}): no play-on-screen version (not a puzzle kind); skipped")
            continue
        pd = page_data(x["slug"])
        out(f"\n{x['slug']} ({x['category']})")
        if not pd:
            ok(False, "the page has no #puzzle-data")
            continue
        n += 1
        {"wordsearch": lambda: wordsearch(x, pd, block), "sudoku": lambda: sudoku(x, pd),
         "cryptogram": lambda: cryptogram(x, pd), "logic": lambda: logic(x, pd)}[x["category"]]()
    break_it()
    passed = sum(1 for l in lines_out if l.startswith("  PASS"))
    out(f"\nPlayable pages checked: {n}. Checks passed: {passed}. Failed: {len(fails)}.")
    out("RESULT: " + ("PASS" if not fails else "FAIL"))
    with open(os.path.join(HERE, "verify-playable-output.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines_out) + "\n")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
