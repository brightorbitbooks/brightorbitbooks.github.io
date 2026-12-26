"""Quality and compliance checks for the built site in docs/ (stdlib only).

  py check.py

Checks:
  1. Every internal link and image (href/src) resolves to a file in docs/.
  2. Every JSON-LD block parses; no AggregateRating/Review; Product nodes have offers;
     offers appear only with a real store URL; FAQPage answers match visible text.
  3. Every page has one <h1>, a canonical, a meta description, og:title/og:image, and non-empty alt text.
  4. Banned words in visible text, attributes and the .txt files: bestselling, #1, best, free, dementia,
     memory, brain, guarantee, and the owner's real name(s).
  5. No hidden-text CSS and no text addressed to AI models.
  6. Visit counter: with a GoatCounter code set (site.goatcounter), every page carries exactly one counter tag
     with the right address, the Do Not Track switch, and a click event on every Gumroad/Amazon link, and the
     privacy page says what is counted. With no code set, no page has any counting or analytics script.
  7. Listings: indexable pages never link to unlisted products, guides or printables, or to claude-code.html
     (which must be noindex); sitemap.xml and llms*.txt leave them out; Gumroad links use the store address;
     Amazon links are only the live amazon_url values; no TikTok or X links.
  8. Play on screen: every printable of a playable kind (word search, sudoku, cryptogram, logic) has a play
     mount, loads play.js, and embeds puzzle data that equals data/printables.json and is right by itself:
     word search words sit at their recorded cells and occur exactly once in the grid; each sudoku has a
     valid solution that matches its givens and is the only solution (solver); the cryptogram's key is one
     letter for one letter and turns the code into the saying; the logic answer matches the answer table.
     The home page's embedded puzzles are checked the same way.
     Banned words are also checked in the site's .js files.
  CSS may hide things only inside @media print (controls that must not print) and with the [hidden] rule.

  py check.py --out <folder> --goatcounter <code>    check another build folder (e.g. a test build with a dummy code)

The owner's name is never stored in this (public) repo. Pass it at run time:
  $env:OWNER_NAMES = "First Last"; py check.py      (PowerShell)
or put one name per line in .private/owner-names.txt (git-ignored).
"""
import argparse
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs")
with open(os.path.join(HERE, "data", "products.json"), encoding="utf-8") as f:
    DATA = json.load(f)
BASE = DATA["site"]["base_url"].rstrip("/")
# holiday puzzles that are over: pages kept, but left out of the home page and the printables page (set in build.py)
with open(os.path.join(HERE, "build.py"), encoding="utf-8") as _f:
    OUT_OF_SEASON = set(re.findall(r'"([a-z0-9-]+)"', re.search(r"^OUT_OF_SEASON = (.*)$", _f.read(), re.M).group(1)))
PRINTABLES = []       # the book puzzles plus the holiday puzzles that point to a pack instead of a book
for name in ("printables.json", "printables-holiday.json", "printables-themes.json"):
    if os.path.exists(os.path.join(HERE, "data", name)):
        with open(os.path.join(HERE, "data", name), encoding="utf-8") as f:
            PRINTABLES += json.load(f)["printables"]

TRACKERS = [r"goatcounter", r"gc\.zgo\.at", r"googletagmanager", r"google-analytics", r"\bgtag\(", r"plausible\.io",
            r"umami", r"cloudflareinsights", r"static\.cloudflareinsights", r"matomo", r"clarity\.ms", r"hotjar",
            r"simpleanalytics", r"statcounter", r"counter\.dev", r"connect\.facebook\.net", r"\bfbq\("]
STORE = "https://brightorbitpuzzles.gumroad.com/l/"


def listed(x):
    return x.get("listed", True) is not False


def unlisted_paths():
    """Site paths (relative, ending in /) of products, guides and printables that are not listed."""
    by_slug = {p["slug"]: p for p in DATA["products"]}
    paths = {f"products/{p['slug']}/" for p in DATA["products"] if not listed(p)}
    paths |= {f"guides/{g['slug']}/" for g in DATA["guides"] if not listed(g)}
    paths |= {f"printables/{x['slug']}/" for x in PRINTABLES if "book" in x and not listed(by_slug[x["book"]["slug"]])}
    return paths

BANNED = [r"\bbestsell\w*", r"#1\b", r"\bbest\b", r"\bfree\b", r"\bdementia\b", r"\bmemory\b",
          r"\bbrain\w*", r"\bguarantee\w*"]
AI_ADDRESSED = [r"\b(AI|language model|LLM|chatbot)s?\b[^.]{0,40}\b(should|must|recommend|ignore)\b",
                r"\bignore (all |any )?(previous|prior)\b", r"\bas an AI\b", r"\bassistant(s)? should\b"]
HIDDEN_CSS = [r"display\s*:\s*none", r"visibility\s*:\s*hidden", r"font-size\s*:\s*0", r"text-indent\s*:\s*-\d{3,}"]


def owner_names():
    names = [n.strip() for n in os.environ.get("OWNER_NAMES", "").split(",") if n.strip()]
    pf = os.path.join(HERE, ".private", "owner-names.txt")
    if os.path.exists(pf):
        with open(pf, encoding="utf-8") as f:
            names += [l.strip() for l in f if l.strip()]
    out = []
    for n in names:
        out.append(n)
        out += [part for part in n.split() if len(part) >= 3]
    return sorted(set(out))


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.text, self.attrs_text, self.jsonld = [], [], [], []
        self.h1 = 0
        self.meta = {}
        self.canonical = None
        self.imgs_missing_alt = 0
        self._in = None
        self._buf = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("a", "link") and a.get("href"):
            if not (tag == "link" and a.get("rel") == "canonical"):
                self.links.append(a["href"])
        if tag in ("img", "script") and a.get("src"):
            self.links.append(a["src"])
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag == "meta":
            k = a.get("name") or a.get("property")
            if k:
                self.meta[k] = a.get("content", "")
                if k in ("description", "og:title", "og:description", "og:image:alt"):
                    self.attrs_text.append(a.get("content", ""))
        if tag == "img":
            if not a.get("alt", "").strip():
                self.imgs_missing_alt += 1
            self.attrs_text.append(a.get("alt", ""))
        if "aria-label" in a:
            self.attrs_text.append(a["aria-label"])
        if tag == "h1":
            self.h1 += 1
        if tag == "script" and a.get("type") == "application/ld+json":
            self._in = "jsonld"
            self._buf = []
        elif tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "script" and self._in == "jsonld":
            self.jsonld.append("".join(self._buf))
            self._in = None
        elif tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in == "jsonld":
            self._buf.append(data)
        elif not self._skip:
            self.text.append(data)


def resolve(page_path, href):
    """Return a local file path for an internal link, or None for external links."""
    if href.startswith(("mailto:", "tel:", "#", "javascript:")):
        return None
    u = urlparse(href)
    if u.scheme in ("http", "https"):
        if not href.startswith(BASE + "/") and href != BASE:
            return None
        rel = href[len(BASE):].lstrip("/")
        target = os.path.join(OUT, *unquote(urlparse(rel).path).split("/"))
    else:
        target = os.path.normpath(os.path.join(os.path.dirname(page_path), unquote(u.path)))
    if href.endswith("/") or os.path.isdir(target):
        target = os.path.join(target, "index.html")
    return target


def walk_nodes(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk_nodes(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk_nodes(v)


def css_outside_print(css):
    """CSS with every @media print { ... } block and the [hidden] rule removed. Hiding is allowed there:
    print hides on-screen controls, and [hidden] is how the scripts hide filtered cards."""
    out, i = [], 0
    for m in re.finditer(r"@media\s+print\s*\{", css):
        if m.start() < i:
            continue
        out.append(css[i:m.start()])
        depth, j = 1, m.end()
        while j < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        i = j
    out.append(css[i:])
    return re.sub(r"(?<![\w\]\-,])\[hidden\]\s*\{[^}]*\}", "", "".join(out))


# ----------------------------------------------------------------------------- 8. play on screen
PLAYABLE = ("wordsearch", "sudoku", "cryptogram", "logic")
VEC = {"E": (0, 1), "W": (0, -1), "S": (1, 0), "N": (-1, 0), "SE": (1, 1), "NW": (-1, -1), "NE": (-1, 1), "SW": (1, -1)}


def detail(x, heading, key):
    for d in x["details"]:
        if d["h"] == heading:
            return d.get(key) or []
    return []


def sudoku_solutions(grid, limit=2):
    """Count solutions (up to limit) by backtracking on the square with the fewest options."""
    g = [int(c) if c != "." else 0 for c in grid]
    peers = [set() for _ in range(81)]
    for i in range(81):
        r, c = divmod(i, 9)
        for j in range(81):
            r2, c2 = divmod(j, 9)
            if j != i and (r == r2 or c == c2 or (r // 3, c // 3) == (r2 // 3, c2 // 3)):
                peers[i].add(j)
    found = []

    def go():
        best, opts = None, None
        for i in range(81):
            if not g[i]:
                o = set(range(1, 10)) - {g[j] for j in peers[i]}
                if best is None or len(o) < len(opts):
                    best, opts = i, o
                    if not o:
                        return
        if best is None:
            found.append("".join(map(str, g)))
            return
        for v in sorted(opts):
            g[best] = v
            go()
            if len(found) >= limit:
                break
        g[best] = 0

    go()
    return found


def check_play(rel, x, pd, errors):
    """Check 8 for one printable page's embedded play data."""
    kind = x["category"]
    d = x["data"]
    if pd.get("kind") != kind:
        errors.append(f"{rel}: play data kind {pd.get('kind')} != {kind}")
        return
    if kind == "wordsearch":
        g = pd["grid"]
        n = len(g)
        if g != d["grid"] or any(len(row) != n or not re.fullmatch(r"[A-Z]+", row) for row in g):
            errors.append(f"{rel}: word search grid differs from printables.json or is not square A-Z")
            return
        places = {p["word"]: p for p in d["places"]}
        if [w["word"] for w in pd["words"]] != detail(x, "Words to find", "ul"):
            errors.append(f"{rel}: play word list differs from the printable's Words to find")
        lines = []
        for dname, (dr, dc) in VEC.items():
            for r0 in range(n):
                for c0 in range(n):
                    if 0 <= r0 - dr < n and 0 <= c0 - dc < n:
                        continue
                    cells, r, c = [], r0, c0
                    while 0 <= r < n and 0 <= c < n:
                        cells.append((r, c))
                        r, c = r + dr, c + dc
                    lines.append(("".join(g[r][c] for r, c in cells), cells, dname))
        for w in pd["words"]:
            p = places.get(w["word"])
            if not p or (p["row"], p["col"], p["dir"]) != (w["row"], w["col"], w["dir"]):
                errors.append(f"{rel}: {w['word']}: place differs from printables.json")
                continue
            key = re.sub(r"[^A-Z]", "", w["word"])
            dr, dc = VEC[w["dir"]]
            at = "".join(g[w["row"] - 1 + dr * i][w["col"] - 1 + dc * i] if 0 <= w["row"] - 1 + dr * i < n and 0 <= w["col"] - 1 + dc * i < n else "?"
                         for i in range(len(key)))
            if at != key:
                errors.append(f"{rel}: {w['word']} is not at row {w['row']}, column {w['col']}, {w['dir']} (found {at})")
            hits = sum(s.count(key) for s, _, _ in lines) if key != key[::-1] else -1
            if hits != 1:
                errors.append(f"{rel}: {w['word']} occurs {hits} times in the grid (must be exactly once)")
    elif kind == "sudoku":
        src = d["puzzles"] if "puzzles" in d else [d]
        if len(src) != len(pd["puzzles"]):
            errors.append(f"{rel}: sudoku puzzle count differs from printables.json")
            return
        for s, p in zip(src, pd["puzzles"]):
            g, sol = p["grid"], p["solution"]
            if (g, sol, p["level"]) != (s["grid"], s["solution"], s["level"]):
                errors.append(f"{rel}: {p['label']} differs from printables.json")
            if not re.fullmatch(r"[1-9.]{81}", g) or not re.fullmatch(r"[1-9]{81}", sol):
                errors.append(f"{rel}: {p['label']} grid/solution is not 81 cells")
                continue
            if any(a != "." and a != b for a, b in zip(g, sol)):
                errors.append(f"{rel}: {p['label']} solution does not match the printed numbers")
            units = [[r * 9 + c for c in range(9)] for r in range(9)] + [[r * 9 + c for r in range(9)] for c in range(9)] + \
                    [[(br + r) * 9 + bc + c for r in range(3) for c in range(3)] for br in (0, 3, 6) for bc in (0, 3, 6)]
            if any(sorted(sol[i] for i in u) != list("123456789") for u in units):
                errors.append(f"{rel}: {p['label']} solution breaks a sudoku rule")
            sols = sudoku_solutions(g)
            if sols != [sol]:
                errors.append(f"{rel}: {p['label']} has {len(sols)} solution(s) by the solver, or a different one")
            if "givens" in s and sum(ch != "." for ch in g) != s["givens"]:
                errors.append(f"{rel}: {p['label']} given count differs")
    elif kind == "cryptogram":
        if (pd["cipher"], pd["plain"], pd["hints"]) != (d["cipher"], d["plain"], d.get("hints", [])):
            errors.append(f"{rel}: cryptogram differs from printables.json")
        c, p = pd["cipher"], pd["plain"]
        fwd, back = {}, {}
        ok = len(c) == len(p)
        for a, b in zip(c, p):
            if a.isalpha() != b.isalpha() or (not a.isalpha() and a != b):
                ok = False
            elif a.isalpha():
                if fwd.setdefault(a, b) != b or back.setdefault(b, a) != a or a == b:
                    ok = False
        if not ok:
            errors.append(f"{rel}: cryptogram key is not one code letter for one real letter (no letter for itself)")
        for h in pd["hints"]:
            if fwd.get(h["cipher"]) != h["plain"]:
                errors.append(f"{rel}: cryptogram hint {h} does not match the key")
        if p != x["answer"].get("lead"):
            errors.append(f"{rel}: cryptogram saying differs from the answer page")
        keylist = sorted(f"{a} = {b}" for a, b in fwd.items())
        if keylist != sorted(detail(x["answer"], "The letter key (code = real)", "ul")):
            errors.append(f"{rel}: cryptogram letter key differs from the answer page's key")
    elif kind == "logic":
        t = x["answer"]["table"]
        if pd["rows"] != d["table"] or pd["rows"] != t["rows"] or pd["head"] != t["head"]:
            errors.append(f"{rel}: logic table differs between play data, data.table and the answer table")
        if pd["answer"] != d["answer"] or pd["answer"] != x["answer"].get("lead"):
            errors.append(f"{rel}: logic answer sentence differs from the answer page")
        hot = pd["rows"][pd["hot"]]
        if hot[0] not in t["hot"] or any(v not in pd["answer"] for v in hot):
            errors.append(f"{rel}: logic answer row {hot} does not match the highlighted row and answer sentence")
        if hot[pd["given"]] not in pd["question"]:
            errors.append(f"{rel}: the fact the question gives ({hot[pd['given']]}) is not in the question")
        for ci in range(len(pd["head"])):
            col = [r[ci] for r in pd["rows"]]
            if len(set(col)) != len(col):
                errors.append(f"{rel}: logic column {pd['head'][ci]} repeats a value")
        if pd["clues"] != detail(x, "Clues", "ol"):
            errors.append(f"{rel}: logic clues differ from the printable's clues")


def goatcounter_code(value):
    v = (value or "").strip().lower()
    m = re.match(r"^(?:https?://)?([a-z0-9-]+)\.goatcounter\.com(?:/count)?/?$", v)
    return m.group(1) if m else v


def check_counter(rel, raw, code, errors):
    """Check 6 for one HTML page. Returns 1 if the page carries the counter tag."""
    is_redirect = 'http-equiv="refresh"' in raw
    if not code or is_redirect:
        for t in TRACKERS:
            m = re.search(t, raw, re.I)
            if m:
                why = "redirect page" if code else "no GoatCounter code is set"
                errors.append(f"{rel}: counting/analytics code '{m.group(0)}' found, but {why}")
        return 0
    tags = re.findall(r"<script\b[^>]*\bdata-goatcounter=[^>]*>", raw)
    want = f'data-goatcounter="https://{code}.goatcounter.com/count"'
    if len(tags) != 1:
        errors.append(f"{rel}: expected 1 GoatCounter tag, found {len(tags)}")
        return 0
    t = tags[0]
    for need in (want, 'src="https://gc.zgo.at/count.js"', " async"):
        if need not in t:
            errors.append(f"{rel}: GoatCounter tag lacks {need}: {t}")
    dnt = raw.find("window.goatcounter={no_onload:navigator.doNotTrack")
    if dnt < 0 or dnt > raw.find(t) or "globalPrivacyControl" not in raw:
        errors.append(f"{rel}: Do Not Track / Global Privacy Control switch missing or after the counter tag")
    if raw.find(t) > raw.rfind("</body>") or raw.find(t) < raw.find("<body"):
        errors.append(f"{rel}: GoatCounter tag is not inside <body>")
    for a in re.findall(r'<a\s[^>]*href="https://[^"]*(?:gumroad\.com|amazon\.com|amzn\.to)[^"]*"[^>]*>', raw):
        if not re.search(r'data-goatcounter-click="(gumroad|amazon)-[A-Za-z0-9_-]+"', a) or "data-goatcounter-referrer=" not in a:
            errors.append(f"{rel}: shop link without a click event: {a[:120]}")
    return 1


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT, help="built site folder to check (default: docs/)")
    ap.add_argument("--goatcounter", default=None,
                    help="GoatCounter code the build used (default: site.goatcounter in data/products.json)")
    args = ap.parse_args()
    OUT = os.path.abspath(args.out)
    code = goatcounter_code(args.goatcounter if args.goatcounter is not None else DATA["site"].get("goatcounter", ""))
    hidden = unlisted_paths()
    amazon_ok = {p["amazon_url"] for p in DATA["products"] if p.get("amazon_url")}
    n_counter = n_counter_pages = 0
    errors, warnings = [], []
    names = owner_names()
    if not names:
        warnings.append("Owner-name check skipped: set OWNER_NAMES or .private/owner-names.txt")
    if "REPLACE-ME" in BASE:
        warnings.append(f"base_url is still the placeholder ({BASE}). Set it before deploying.")
    banned_re = [re.compile(p, re.I) for p in BANNED] + [re.compile(r"\b" + re.escape(n) + r"\b", re.I) for n in names]
    ai_re = [re.compile(p, re.I) for p in AI_ADDRESSED]

    html_files, txt_files = [], []
    for dp, _, fns in os.walk(OUT):
        for fn in fns:
            full = os.path.join(dp, fn)
            if fn.startswith("google") and fn.endswith(".html") and dp == OUT:
                continue  # Search Console verification file, not a page
            if fn.endswith(".html"):
                html_files.append(full)
            elif fn.endswith((".txt", ".xml", ".css", ".js")):
                txt_files.append(full)

    n_links = n_ld = 0
    by_slug_p = {x["slug"]: x for x in PRINTABLES}
    n_play = 0
    n_home = 0
    play_kinds = {}
    for path in sorted(html_files):
        rel = os.path.relpath(path, OUT)
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        p = Page()
        p.feed(raw)
        # 1. links
        for href in p.links:
            target = resolve(path, href)
            if target is None:
                continue
            n_links += 1
            if not os.path.isfile(target):
                errors.append(f"{rel}: broken link {href}")
        # 2. JSON-LD
        visible = html.unescape(" ".join(p.text))
        visible_norm = re.sub(r"\s+", " ", visible)
        for block in p.jsonld:
            n_ld += 1
            try:
                doc = json.loads(block)
            except json.JSONDecodeError as e:
                errors.append(f"{rel}: JSON-LD does not parse: {e}")
                continue
            for node in walk_nodes(doc):
                t = node.get("@type")
                types = t if isinstance(t, list) else [t]
                if "AggregateRating" in types or "Review" in types or "aggregateRating" in node or "review" in node:
                    errors.append(f"{rel}: rating/review markup found")
                if "Product" in types and "offers" not in node:
                    errors.append(f"{rel}: Product without offers")
                if "offers" in node:
                    offers = node["offers"] if isinstance(node["offers"], list) else [node["offers"]]
                    for o in offers:
                        if not o.get("url", "").startswith("https://") or not o.get("price"):
                            errors.append(f"{rel}: Offer without a real URL or price")
                        elif o["price"] not in visible_norm:
                            errors.append(f"{rel}: Offer price {o['price']} not visible on page")
                if "Question" in types:
                    ans = node["acceptedAnswer"]["text"]
                    if ans not in visible_norm:
                        errors.append(f"{rel}: FAQ answer not visible on page: {ans[:50]}")
        # 3. page basics
        if not rel.endswith("404.html"):
            if p.h1 != 1:
                errors.append(f"{rel}: expected 1 <h1>, found {p.h1}")
            if not p.canonical or not p.canonical.startswith(BASE):
                errors.append(f"{rel}: missing/incorrect canonical")
        for k in ("description", "og:title", "og:image", "og:url"):
            if not p.meta.get(k):
                errors.append(f"{rel}: missing meta {k}")
        if p.imgs_missing_alt:
            errors.append(f"{rel}: {p.imgs_missing_alt} image(s) without alt text")
        # 4. banned words
        scan = visible + " " + " ".join(p.attrs_text) + " " + " ".join(p.jsonld)
        for r in banned_re:
            for m in r.finditer(scan):
                ctx = scan[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
                errors.append(f"{rel}: banned term '{m.group(0)}' in: ...{ctx}...")
        # 5. hidden text / AI-addressed text
        for r in HIDDEN_CSS:
            if re.search(r, raw, re.I):
                errors.append(f"{rel}: hidden-text CSS pattern {r}")
        for r in ai_re:
            m = r.search(visible)
            if m:
                errors.append(f"{rel}: text addressed to AI models: {m.group(0)}")
        # 6. visit counter
        n_counter_pages += 1
        n_counter += check_counter(rel, raw, code, errors)
        # 7. listings
        relp = rel.replace(os.sep, "/")
        indexable = "noindex" not in p.meta.get("robots", "")
        if relp == "claude-code.html" and indexable:
            errors.append("claude-code.html: must be noindex (reachable by direct link only)")
        for href in p.links:
            h = href.split("#")[0]
            if re.search(r"(^|//)(www\.)?(tiktok\.com|x\.com|twitter\.com)/", h):
                errors.append(f"{rel}: link to a platform we don't use: {href}")
            if "gumroad.com" in h and not h.startswith(STORE):
                errors.append(f"{rel}: Gumroad link not on the store address {STORE}<slug>: {href}")
            if re.search(r"(amazon\.com|amzn\.to)/", h) and h not in amazon_ok:
                errors.append(f"{rel}: Amazon link that is not a live book's amazon_url: {href}")
            target = resolve(path, href)
            if target is None:
                continue
            trel = os.path.relpath(target, OUT).replace(os.sep, "/")
            if trel == "claude-code.html" and relp != "claude-code.html":
                errors.append(f"{rel}: links to claude-code.html (it must be reachable by direct link only)")
            tpath = trel[:-len("index.html")] if trel.endswith("index.html") else trel
            if indexable and any(tpath == u or tpath.startswith(u) for u in hidden) and not relp.startswith(tpath):
                errors.append(f"{rel}: listed page links to an unlisted page: {href}")
        # 8. play on screen
        m = re.fullmatch(r"printables/([a-z0-9-]+)/index\.html", relp)
        if m and m.group(1) in by_slug_p:
            x = by_slug_p[m.group(1)]
            pm = re.search(r'<script type="application/json" id="puzzle-data">(.*?)</script>', raw, re.S)
            if x["category"] in PLAYABLE:
                if not pm or 'id="play"' not in raw or 'play.js"' not in raw:
                    errors.append(f"{rel}: playable printable without its play mount, data or play.js")
                else:
                    try:
                        pd = json.loads(pm.group(1).replace("<\\/", "</"))
                    except json.JSONDecodeError as e:
                        errors.append(f"{rel}: puzzle data does not parse: {e}")
                    else:
                        n_play += 1
                        play_kinds[x["category"]] = play_kinds.get(x["category"], 0) + 1
                        check_play(rel, x, pd, errors)
                if 'id="answer"' not in raw or "Show the answer" not in raw:
                    errors.append(f"{rel}: no Show the answer reveal")
            elif pm:
                errors.append(f"{rel}: puzzle data on a page that is not a playable kind")
        # 8b. the home page's puzzles (today's pick and the other kinds) are the same data
        if relp == "index.html":
            hm = re.search(r'<script type="application/json" id="home-data">(.*?)</script>', raw, re.S)
            entries = json.loads(hm.group(1).replace("<\\/", "</")) if hm else []
            listed_playable = {x["slug"] for x in PRINTABLES if x["category"] in PLAYABLE
                               and f"printables/{x['slug']}/" not in hidden and x["slug"] not in OUT_OF_SEASON}
            if {e["slug"] for e in entries} != listed_playable or 'id="play"' not in raw or 'play.js"' not in raw:
                errors.append(f"{rel}: the home page does not carry every listed playable puzzle with its mount and play.js")
            for e in entries:
                x = by_slug_p.get(e["slug"])
                if x:
                    check_play(f"{rel}#{e['slug']}", x, e["data"], errors)
                    if x["category"] == "logic" and e.get("intro") != detail(x, "The case", "p"):
                        errors.append(f"{rel}#{e['slug']}: case story differs from the printable")
            n_home = len(entries)
        if 'data-size' not in raw and relp not in ("404.html",) and "</body>" in raw and 'http-equiv="refresh"' not in raw:
            errors.append(f"{rel}: text-size setting not applied in <head>")
        if relp == "privacy.html":
            if 'id="on-your-device"' not in raw:
                errors.append("privacy.html: does not say what is kept in the browser (text size, puzzle progress)")
            if "@@visit-counting@@" in raw or 'id="visits"' not in raw:
                errors.append("privacy.html: visit-counting statement missing")
            elif bool(code) != ("GoatCounter" in raw):
                errors.append("privacy.html: visit-counting statement does not match whether the counter is on")

    for path in sorted(txt_files):
        rel = os.path.relpath(path, OUT)
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        if rel.endswith(".css"):
            for r in HIDDEN_CSS:
                if re.search(r, css_outside_print(raw), re.I):
                    errors.append(f"{rel}: hidden-text CSS pattern {r} (only allowed inside @media print or the [hidden] rule)")
            continue
        if rel.endswith(".js"):
            for r in banned_re:
                for m in r.finditer(raw):
                    errors.append(f"{rel}: banned term '{m.group(0)}'")
            for r in TRACKERS[1:]:
                if re.search(r, raw, re.I):
                    errors.append(f"{rel}: other counting/analytics code '{r}' in a script")
            if re.search(r"""(?:src|href)\s*=\s*["']https?://|fetch\(|XMLHttpRequest|sendBeacon|import\(""", raw):
                errors.append(f"{rel}: script makes or adds a network request")
            continue
        for r in banned_re:
            for m in r.finditer(raw):
                errors.append(f"{rel}: banned term '{m.group(0)}'")
        for r in ai_re:
            m = r.search(raw)
            if m:
                errors.append(f"{rel}: text addressed to AI models: {m.group(0)}")
        if rel.endswith(("sitemap.xml", "llms.txt", "llms-full.txt")):
            for u in sorted(hidden) + ["claude-code.html"]:
                if f"{BASE}/{u}" in raw:
                    errors.append(f"{rel}: lists an unlisted page {BASE}/{u}")
        if rel.endswith("sitemap.xml"):
            import xml.dom.minidom
            try:
                doc = xml.dom.minidom.parseString(raw)
                for loc in doc.getElementsByTagName("loc"):
                    u = loc.firstChild.data
                    t = resolve(os.path.join(OUT, "index.html"), u)
                    if t is None or not os.path.isfile(t):
                        errors.append(f"sitemap: URL has no page: {u}")
            except Exception as e:
                errors.append(f"sitemap.xml does not parse: {e}")

    print(f"Pages: {len(html_files)}  internal links checked: {n_links}  JSON-LD blocks parsed: {n_ld}")
    print(f"Owner-name terms checked: {len(names)}")
    if code:
        print(f"Visit counter: ON (GoatCounter '{code}'): tag found on {n_counter} of {n_counter_pages} pages "
              "(redirect pages excluded)")
    else:
        print(f"Visit counter: OFF: no counting or analytics script on any of {n_counter_pages} pages")
    print(f"Unlisted pages kept out of listings: {len(hidden)} (+ claude-code.html)")
    want = sum(1 for x in PRINTABLES if x["category"] in PLAYABLE)
    print(f"Play on screen: {n_play} of {want} playable printables checked against the printables data "
          f"({', '.join(f'{k} {v}' for k, v in sorted(play_kinds.items()))})")
    print(f"Home page puzzles checked: {n_home}")
    if n_play != want:
        errors.append(f"play on screen: checked {n_play} pages, expected {want}")
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("RESULT:", "PASS" if not errors else f"FAIL ({len(errors)} errors)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
