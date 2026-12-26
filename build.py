"""Build the Bright Orbit static site from data/products.json + templates/ + content/.

Python standard library only. Output goes to docs/ (GitHub Pages: "Deploy from branch", folder /docs).

Usage
  py build.py                                   build with the base URL stored in data/products.json
  py build.py --base-url https://name.github.io  set the final site address (saved), then build
  py build.py --set large-print-sudoku-for-adults-vol-1 asin=B0XXXXXXXX amazon_url=https://www.amazon.com/dp/B0XXXXXXXX
                                                set fields on one product (saved), then build
  py build.py --set what-if-science-activity-book status=live

Re-running after adding an Amazon URL updates every page, the JSON-LD (adds Product + Offer),
the Buy buttons, sitemap.xml, llms.txt and llms-full.txt.

What the site lists (one flag per item, data kept):
  py build.py --set <product-slug> listed=false   page still builds at the same address, marked noindex, and is
                                                left out of the menu, home page, products page, related links,
                                                sitemap and llms.txt. listed=true puts it back.
  Guides take the same flag in data/products.json ("listed": false). A printable page is listed only when the
  book it comes from is listed.

Visit counting (GoatCounter, no cookies). Off until a site code is set:
  py build.py --set goatcounter=<code>          turn it on (same as: --set site goatcounter=<code>), then build
  py build.py --set goatcounter=                turn it off again
  py build.py --set goatcounter=test1 --no-save --out <folder>   try it in another folder without saving
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import secrets
import shutil
from string import Template

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "products.json")
PRINTABLES = os.path.join(HERE, "data", "printables.json")
# holiday puzzles that come from no book: their "pack" names the printable pack they point to (tools/holiday/)
HOLIDAY = os.path.join(HERE, "data", "printables-holiday.json")
# everyday-theme word searches matched to the most-watched Shorts; their "pack" is Pack 1 (tools/themes/)
THEMES = os.path.join(HERE, "data", "printables-themes.json")
WINTER_PACK = "winter-large-print-puzzles"
# puzzles whose holiday has passed: their pages stay live and in the sitemap, but the printables page, the home page
# and the daily pick leave them out. Add the New Year's one after Jan 1; empty this in November.
OUT_OF_SEASON = {"christmas-large-print-word-search", "christmas-cryptogram-large-print"}
PRINTABLE_GROUPS = [
    ("wordsearch", "Word searches"),
    ("sudoku", "Sudoku"),
    ("logic", "Mystery logic puzzles"),
    ("cryptogram", "Cryptogram"),
    ("kids", "Science activities for kids 8-12"),
]
OUT_DEFAULT = os.path.join(HERE, "docs")
# Short names for the hub filter buttons and card badges
KIND_LABELS = {"wordsearch": "Word search", "sudoku": "Sudoku", "logic": "Logic mystery",
               "cryptogram": "Cryptogram", "kids": "Kids' science"}
# Kinds that get a play-on-screen version (static/play.js), built from the same data as the printable
PLAYABLE = ("wordsearch", "sudoku", "cryptogram", "logic")

STATUS_LABELS = {
    "in_review": "Submitted to Amazon, in review",
    "launching_soon": "Launching soon",
    "coming_soon": "Coming soon",
    "live": "Available now",
}
SECTION_ORDER = [
    ("Available now on Amazon and Gumroad", lambda p: p["kind"] == "digital" or p.get("amazon_url")),
    ("Books coming soon to Amazon", lambda p: p["kind"] == "book" and p["status"] in ("in_review", "launching_soon") and not p.get("amazon_url")),
    ("In preparation", lambda p: p["status"] == "coming_soon" and not p.get("amazon_url")),
]

esc = lambda s: html.escape(str(s), quote=True)

DEFAULT_OG_ALT = "Bright Orbit Puzzles: large-print puzzles for adults, to print at home or for a group"
TRADEMARKS = ["Amazon", "Kindle Direct Publishing", "Gumroad"]


# ----------------------------------------------------------------------------- data

def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def load_printables():
    """data/printables.json is written by the marketing printables generator (real puzzles from the books,
    rendered to static/printables/). data/printables-holiday.json has the same shape and is listed first
    (holiday season), then data/printables-themes.json. The site builds without any of them."""
    items = []
    for path in (HOLIDAY, THEMES, PRINTABLES):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                items += json.load(f)["printables"]
    return items


def save(data):
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def coerce(v):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    return v


GOATCOUNTER_CODE = re.compile(r"^[a-z0-9][a-z0-9-]{1,49}$")


def goatcounter_code(value):
    """Accept a bare site code ('brightorbit'), 'brightorbit.goatcounter.com' or the full
    'https://brightorbit.goatcounter.com/count' address, and return the bare code ('' = off)."""
    v = (value or "").strip().lower()
    if not v:
        return ""
    m = re.match(r"^(?:https?://)?([a-z0-9-]+)\.goatcounter\.com(?:/count)?/?$", v)
    code = m.group(1) if m else v
    if not GOATCOUNTER_CODE.match(code):
        raise SystemExit(f"goatcounter: '{value}' is not a GoatCounter site code "
                         "(letters, digits and hyphens, e.g. brightorbit)")
    return code


def apply_sets(data, sets):
    by_slug = {p["slug"]: p for p in data["products"]}
    for item in sets:
        if "=" in item[0]:          # shorthand for site settings: --set goatcounter=<code>
            item = ["site"] + list(item)
        slug, *pairs = item
        if slug == "site":
            target = data["site"]
        elif slug in by_slug:
            target = by_slug[slug]
        else:
            raise SystemExit(f"--set: unknown product slug '{slug}'. Known: {', '.join(by_slug)}")
        for pair in pairs:
            if "=" not in pair:
                raise SystemExit(f"--set: expected key=value, got '{pair}'")
            k, v = pair.split("=", 1)
            obj = target
            *parents, last = k.split(".")  # dotted keys reach nested fields, e.g. founding_code.active=false
            for part in parents:
                obj = obj.setdefault(part, {})
            if slug == "site" and k == "goatcounter":
                v = goatcounter_code(v)
                obj[last] = v
            else:
                obj[last] = coerce(v)
            print(f"set {slug}.{k} = {v!r}")


# ----------------------------------------------------------------------------- helpers

def page_url(base, path):
    return base + "/" + path


def listed(x):
    """Products and guides are listed unless their data says "listed": false."""
    return x.get("listed", True) is not False


def is_available(p):
    if p["kind"] == "digital":
        return bool(p.get("gumroad_url"))
    return bool(p.get("amazon_url"))


def status_label(p):
    if p["kind"] == "book" and p.get("amazon_url"):
        return "Available on Amazon"
    return STATUS_LABELS[p["status"]]


def shelf_name(p):
    """A book's name under its cover on a shelf that already says large print."""
    return p["short_name"].replace("Large Print ", "").replace(" for Adults", "")


def image_rel(p):
    if p.get("cover_source") or p.get("image_source"):
        return f"images/{p['slug']}.png"
    return ""


def money(v):
    return f"${v}"


def strip_tags(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S)
    s = re.sub(r"</(p|h\d|li|tr|caption|ol|ul|table)>", "\n", s)
    s = re.sub(r"<li[^>]*>", "- ", s)
    s = re.sub(r"</t[dh]>", " | ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return "\n".join(line.strip() for line in s.splitlines()).strip()


def jsonld_block(graph):
    doc = {"@context": "https://schema.org", "@graph": graph}
    text = json.dumps(doc, indent=1, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{text}\n</script>'


def json_script(id_, obj):
    """Data for the page's own scripts (not shown, not schema.org)."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/json" id="{id_}">{text}</script>'


def detail(x, heading, key):
    """The list or paragraphs under one heading of a printable's "details"."""
    for d in x["details"]:
        if d["h"] == heading:
            return d.get(key) or []
    return []


def printable_level(x):
    """Difficulty, only where the puzzle data records one (sudoku level, logic tier)."""
    d = x.get("data") or {}
    if x["category"] == "sudoku":
        levels = {p["level"] for p in d.get("puzzles", [d])}
        return levels.pop() if len(levels) == 1 else ""
    if x["category"] == "logic":
        return d.get("tier", "")
    return ""


def play_data(x):
    """What static/play.js needs to play this printable on screen, taken from the same data as the
    printable page (data/printables.json). None for kinds that are not playable. check.py verifies it."""
    d = x.get("data") or {}
    kind = x["category"]
    if kind == "wordsearch":
        listed_words = detail(x, "Words to find", "ul")
        by_word = {p["word"]: p for p in d["places"]}
        if sorted(listed_words) != sorted(by_word):
            raise SystemExit(f"{x['slug']}: 'Words to find' does not match data.places")
        return {"kind": kind, "grid": d["grid"],
                "words": [{"word": w, "row": by_word[w]["row"], "col": by_word[w]["col"], "dir": by_word[w]["dir"]}
                          for w in listed_words]}
    if kind == "sudoku":
        puzzles = d["puzzles"] if "puzzles" in d else [d]
        return {"kind": kind, "puzzles": [{"label": f'Puzzle {p["puzzle"]}', "level": p["level"],
                                          "grid": p["grid"], "solution": p["solution"]} for p in puzzles]}
    if kind == "cryptogram":
        return {"kind": kind, "cipher": d["cipher"], "plain": d["plain"], "hints": d.get("hints", [])}
    if kind == "logic":
        head = x["answer"]["table"]["head"]
        rows = d["table"]
        hot = [r for r in rows if r[0] in x["answer"]["table"]["hot"]]
        question = " ".join(detail(x, "The question", "p"))
        if len(hot) != 1:
            raise SystemExit(f"{x['slug']}: expected one answer row")
        given = [i for i, v in enumerate(hot[0]) if i > 0 and v in question]
        if len(given) != 1:
            raise SystemExit(f"{x['slug']}: cannot tell which fact the question gives")
        return {"kind": kind, "head": head, "rows": rows, "hot": rows.index(hot[0]), "answer": d["answer"],
                "question": question, "given": given[0], "clues": detail(x, "Clues", "ol")}
    return None


def glyph(x):
    """A small square icon drawn from the puzzle's own data (decorative, hidden from screen readers)."""
    d = x.get("data") or {}
    kind = x["category"]
    at = (10, 24, 38)
    parts = ['<rect class="under" x="6" y="6" width="45" height="45" rx="5"/>',
             '<rect class="frame" x="1" y="1" width="46" height="46" rx="4"/>']
    text = lambda cx, cy, ch: f'<text x="{cx}" y="{cy + 4}">{esc(ch)}</text>'
    if kind == "wordsearch":
        n = len(d["grid"])
        step = {"E": (0, 1), "S": (1, 0), "SE": (1, 1)}
        w = next((p for p in d["places"] if p["dir"] in step and p["row"] + 2 <= n and p["col"] + 2 <= n), None)
        r0, c0 = (w["row"] - 1, w["col"] - 1) if w else (0, 0)
        if w:
            dr, dc = step[w["dir"]]
            parts.append(f'<line class="mark" x1="{at[0]}" y1="{at[0]}" x2="{at[2 * dc]}" y2="{at[2 * dr]}"/>')
        parts += [text(at[c], at[r], d["grid"][r0 + r][c0 + c]) for r in range(3) for c in range(3)]
    elif kind == "sudoku":
        grid = (d["puzzles"][0] if "puzzles" in d else d)["grid"]
        first = next(i for i in (r * 9 + c for r in range(3) for c in range(3)) if grid[i] != ".")
        parts.append(f'<rect class="mark" x="{at[first % 9] - 7}" y="{at[first // 9] - 7}" width="14" height="14" rx="2"/>')
        parts += [f'<line class="rule" x1="{v}" y1="2" x2="{v}" y2="46"/><line class="rule" x1="2" y1="{v}" x2="46" y2="{v}"/>'
                  for v in (17, 31)]
        parts += [text(at[c], at[r], grid[r * 9 + c]) for r in range(3) for c in range(3) if grid[r * 9 + c] != "."]
    elif kind == "cryptogram":
        hints = {h["cipher"]: h["plain"] for h in d.get("hints", [])}
        for i, ch in enumerate([c for c in d["cipher"] if c.isalpha()][:3]):
            if ch in hints:
                parts.append(f'<rect class="mark" x="{at[i] - 6}" y="9" width="12" height="17" rx="2"/>' + text(at[i], 17, hints[ch]))
            parts.append(f'<line class="rule" x1="{at[i] - 5}" y1="28" x2="{at[i] + 5}" y2="28"/>' + text(at[i], 37, ch))
    elif kind == "logic":
        # an empty solving grid with a few marks; it shows nothing about any answer
        # initials from this case's own grid, each list in ABC order, so nothing hints at the answer
        rows = d["table"]
        # guests down the side; along the top, the first other list whose entries start with letters
        down = sorted(r[0] for r in rows)[:2]
        others = (sorted(r[i] for r in rows)[:2] for i in range(1, len(rows[0])))
        along = next((c for c in others if all(v[0].isalpha() for v in c)), down)
        parts.append('<rect class="mark" x="3" y="3" width="13" height="13"/>')
        parts += [f'<line class="rule" x1="{v}" y1="2" x2="{v}" y2="46"/><line class="rule" x1="2" y1="{v}" x2="46" y2="{v}"/>'
                  for v in (17, 31)]
        parts += [text(at[0], at[i + 1], name[0].upper()) for i, name in enumerate(down)]
        parts += [text(at[i + 1], at[0], item[0].upper()) for i, item in enumerate(along)]
    else:
        parts += [f'<line class="rule" x1="10" y1="{v}" x2="38" y2="{v}"/>' for v in at]
    return f'<svg class="glyph k-{kind}" viewBox="0 0 52 52" aria-hidden="true" focusable="false">{"".join(parts)}</svg>'


def short_title(x):
    """The name of a puzzle inside a list that already says what kind it is."""
    t = x["title"]
    if x["category"] == "wordsearch":
        return re.sub(r" Large Print Word Search$", "", t)
    if x["category"] == "sudoku":
        m = re.search(r"No\. (\d+)", t)
        return f"Daily No. {m.group(1)}" if m else "Two-puzzle set"
    if x["category"] == "logic":
        m = re.search(r"Case \d+.*$", t)
        return m.group(0) if m else t
    return t.split(":")[0]


class Site:
    def __init__(self, data, out, today):
        self.data = data
        self.s = data["site"]
        self.base = self.s["base_url"].rstrip("/")
        self.out = out
        self.today = today
        self.all_products = data["products"]
        self.by_slug = {p["slug"]: p for p in self.all_products}
        self.products = [p for p in self.all_products if listed(p)]           # what the site lists
        self.all_guides = data["guides"]
        self.guides = [g for g in self.all_guides if listed(g)]
        self.all_printables = load_printables()
        # a printable page is listed only when the book it comes from is listed (pack puzzles have no book)
        self.printables = [x for x in self.all_printables if "pack" in x or listed(self.by_slug[x["book"]["slug"]])]
        self.in_season = [x for x in self.printables if x["slug"] not in OUT_OF_SEASON]
        self.gc_code = goatcounter_code(self.s.get("goatcounter", ""))
        self.pages = []  # (path, title) for sitemap
        with open(os.path.join(HERE, "templates", "base.html"), encoding="utf-8") as f:
            self.base_tpl = Template(f.read())
        with open(os.path.join(HERE, "templates", "product.html"), encoding="utf-8") as f:
            self.product_tpl = Template(f.read())

    # -- urls
    def rel(self, depth):
        return "../" * depth if depth else "./"

    def product_path(self, slug):
        return f"products/{slug}/"

    def guide_path(self, slug):
        return f"guides/{slug}/"

    def resolve_tokens(self, text, root):
        def rep(m):
            kind, slug = m.group(1), m.group(2)
            if kind == "product":
                if slug not in self.by_slug:
                    raise SystemExit(f"unknown product token {slug}")
                return root + self.product_path(slug)
            if kind == "guide":
                return root + self.guide_path(slug)
            raise SystemExit(f"unknown token {kind}")
        return re.sub(r"@@(product|guide):([a-z0-9-]+)@@", rep, text)

    # -- schema.org
    def org(self):
        s = self.s
        return {
            "@type": "Organization",
            "@id": self.base + "/#organization",
            "name": s["name"],
            "alternateName": [b["name"] for b in s["brands"] if b["name"] != s["name"] and listed(b)],
            "url": self.base + "/",
            "logo": {"@type": "ImageObject", "url": self.base + "/images/logo.png", "width": 512, "height": 512},
            "description": s["description"],
            "sameAs": [x["url"] for x in s.get("social", [])] + s.get("same_as", []),
        }

    def crumbs_ld(self, items):
        return {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": name, "item": page_url(self.base, path)}
                for i, (name, path) in enumerate(items)
            ],
        }

    def crumbs_html(self, items, root):
        lis = []
        for i, (name, path) in enumerate(items):
            if i == len(items) - 1:
                lis.append(f'<li aria-current="page">{esc(name)}</li>')
            else:
                href = root + path if path else root
                lis.append(f'<li><a href="{href}">{esc(name)}</a></li>')
        return f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{"".join(lis)}</ol></nav>'

    def faq_ld(self, faq):
        return {
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq
            ],
        }

    def product_ld(self, p, url):
        img = image_rel(p)
        org_ref = {"@id": self.base + "/#organization"}
        if p["kind"] == "digital":
            node = {
                "@type": "Product",
                "@id": url + "#product",
                "name": p["title"],
                "description": p["summary"],
                "url": url,
                "brand": {"@type": "Brand", "name": p["brand"]},
                "manufacturer": org_ref,
                "offers": [
                    {
                        "@type": "Offer",
                        "name": o["name"],
                        "price": o["price"],
                        "priceCurrency": o["currency"],
                        "availability": "https://schema.org/InStock",
                        "url": p["gumroad_url"],
                        "seller": org_ref,
                    }
                    for o in p["offers"]
                ],
            }
            if img:
                node["image"] = self.base + "/" + img
            return node
        node = {
            "@type": "Book",
            "@id": url + "#book",
            "name": p["title"],
            "description": p["summary"],
            "url": url,
            "author": {"@type": "Organization", "name": p["brand"]},
            "publisher": org_ref,
            "inLanguage": "en",
            "bookFormat": "https://schema.org/" + p.get("book_format", "Paperback"),
        }
        if p.get("subtitle"):
            node["alternativeHeadline"] = p["subtitle"]
        if p.get("pages"):
            node["numberOfPages"] = p["pages"]
        if p.get("isbn"):
            node["isbn"] = p["isbn"]
        if img:
            node["image"] = self.base + "/" + img
        if p.get("series"):
            node["isPartOf"] = {"@type": "BookSeries", "name": p["series"]}
            if p.get("volume"):
                node["position"] = p["volume"]
        if p.get("audience_age"):
            lo, hi = p["audience_age"]
            node["typicalAgeRange"] = f"{lo}-{hi}"
            node["audience"] = {"@type": "PeopleAudience", "suggestedMinAge": lo, "suggestedMaxAge": hi}
        if p.get("asin"):
            node["identifier"] = {"@type": "PropertyValue", "propertyID": "ASIN", "value": p["asin"]}
        # Product + Offer only when a real store URL and a real price exist.
        if p.get("amazon_url") and p.get("list_price"):
            node["@type"] = ["Book", "Product"]
            node["brand"] = {"@type": "Brand", "name": p["brand"]}
            node["offers"] = {
                "@type": "Offer",
                "price": p["list_price"],
                "priceCurrency": p.get("currency", "USD"),
                "availability": "https://schema.org/InStock",
                "url": p["amazon_url"],
            }
        return node

    # -- rendering
    def follow_html(self):
        social = self.s.get("social") or []
        if not social:
            return ""
        links = ", ".join(f'<a href="{esc(x["url"])}" rel="noopener">{esc(x["name"])}</a>' for x in social)
        return f"<p>Follow Bright Orbit Puzzles on {links}.</p>"

    def trademarks_html(self, body):
        names = list(TRADEMARKS) + [x["name"] for x in self.s.get("social") or []]
        if "Claude" in body:
            names += ["Claude", "Claude Code"]
        names = list(dict.fromkeys(names))
        return (", ".join(names[:-1]) + " and " + names[-1] +
                " are trademarks of their owners. Bright Orbit is not affiliated with or endorsed by them.")

    def nav(self, root, current):
        items = []
        if self.printables:
            items.append(("Puzzles", "printables/"))
        items += [("Packs &amp; books", "products/"), ("For groups", "activity-directors/"), ("About", "about/")]
        out = []
        for name, path in items:
            cur = ' aria-current="page"' if current == path else ""
            out.append(f'<a href="{root}{path}"{cur}>{name}</a>')
        return "".join(out)

    def write(self, path, body, title, description, depth, graph, og_type="website", og_image=None,
              og_image_alt=None, og_extra="", current="", noindex=False, absolute_root=False, play=False):
        root = (self.base + "/") if absolute_root else self.rel(depth)
        scripts = f'<script src="{root}site.js" defer></script>'
        if play:
            scripts += f'\n<script src="{root}play.js" defer></script>'
        canonical = page_url(self.base, path)
        ver = []
        if self.s.get("google_site_verification"):
            ver.append(f'<meta name="google-site-verification" content="{esc(self.s["google_site_verification"])}">')
        if self.s.get("bing_msvalidate"):
            ver.append(f'<meta name="msvalidate.01" content="{esc(self.s["bing_msvalidate"])}">')
        if self.s.get("pinterest_domain_verify"):
            ver.append(f'<meta name="p:domain_verify" content="{esc(self.s["pinterest_domain_verify"])}">')
        body = self.resolve_tokens(body, root)
        page = self.base_tpl.substitute(
            title=esc(title),
            description=esc(description),
            canonical=esc(canonical),
            verification="\n".join(ver),
            og_type=og_type,
            og_title=esc(title),
            og_image=esc(og_image or (self.base + "/images/og-default.png")),
            og_image_alt=esc(og_image_alt or DEFAULT_OG_ALT),
            og_extra=og_extra,
            root=root,
            jsonld=jsonld_block(graph),
            nav=self.nav(root, current),
            body=body,
            follow=self.follow_html(),
            trademarks=self.trademarks_html(body),
            updated=self.today,
            scripts=scripts,
        )
        if noindex:
            page = page.replace('<meta name="robots" content="index, follow">', '<meta name="robots" content="noindex">')
        fname = path + "index.html" if (path == "" or path.endswith("/")) else path
        full = os.path.join(self.out, *fname.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(page)
        if not noindex:
            self.pages.append(path)

    def cover_html(self, p, root, cls="cover"):
        img = image_rel(p)
        if img:
            w, h = (1280, 720) if p["kind"] == "digital" else (600, 783)
            extra = " wide" if p["kind"] == "digital" else ""
            return (f'<img class="{cls}{extra}" src="{root}{img}" width="{w}" height="{h}" '
                    f'alt="{esc(p["image_alt"])}" loading="lazy">')
        return f'<div class="cover-placeholder" role="img" aria-label="Cover not yet available">{esc(p["title"])}<span>COVER COMING SOON</span></div>'

    def card(self, p, root):
        """One book or pack as a ruled row; the whole row is one link (the title)."""
        href = root + self.product_path(p["slug"])
        return (f'<div class="card linkcard">{self.cover_html(p, root, cls="")}<div>'
                f'<h3><a class="cardlink" href="{href}">{esc(p["short_name"])}</a></h3>'
                f'<p><span class="status{" live" if is_available(p) else ""}">{esc(status_label(p))}</span></p>'
                f'<p>{esc(p["summary"])}</p></div></div>')

    def shelf(self, items, root):
        return '<ul class="shelf">' + "".join(
            f'<li><a href="{root}{self.product_path(p["slug"])}">{self.cover_html(p, root, cls="")}'
            f'<b class="t">{esc(shelf_name(p))}</b><span class="st">{esc(status_label(p))}</span></a></li>' for p in items) + "</ul>"

    def buy_html(self, p):
        parts = []
        if p["kind"] == "digital":
            for o in p["offers"]:
                parts.append(f'<p class="price">{esc(o["name"])}: {money(o["price"])}</p>')
            fc = p.get("founding_code") or {}
            if fc.get("active"):
                parts.append(f'<p class="note">{esc(fc["text"])}</p>')
            parts.append(f'<a class="btn" href="{esc(p["gumroad_url"])}" rel="noopener">Buy on Gumroad</a>')
            parts.append('<p class="note">Instant ZIP download through Gumroad. 30-day refund through Gumroad.</p>')
            return "".join(parts)
        if p.get("show_price") and p.get("list_price"):
            label = p.get("price_label", "List price")
            parts.append(f'<p class="price">{esc(label)}: {money(p["list_price"])}'
                         '<small>Amazon sets the final selling price at checkout.</small></p>')
        if p.get("amazon_url"):
            parts.append(f'<a class="btn" href="{esc(p["amazon_url"])}" rel="noopener">Buy on Amazon</a>')
        else:
            parts.append('<span class="soon">Coming soon to Amazon</span>')
        return "".join(parts)

    # -- pages
    def build_product(self, p):
        path = self.product_path(p["slug"])
        url = page_url(self.base, path)
        root = self.rel(2)
        crumbs = [("Home", ""), ("Products", "products/"), (p["short_name"], path)]
        kicker = esc(p["brand"])
        if p.get("series") and p.get("volume"):
            kicker += f" &middot; Volume {p['volume']}"
        lines = "".join(f"<p>{esc(l)}</p>" for l in p["lines"])
        inside = "".join(f"<li>{esc(x)}</li>" for x in p["whats_inside"])
        specs_rows = list(p["specs"])
        if p["kind"] == "book":
            if p.get("asin"):
                specs_rows.append(["ASIN", p["asin"]])
            specs_rows.append(["Availability", "On Amazon" if p.get("amazon_url") else "Coming soon to Amazon"])
        specs = "".join(f'<tr><th scope="row">{esc(k)}</th><td>{esc(v)}</td></tr>' for k, v in specs_rows)
        faq = list(p["faq"])
        if p["kind"] == "book" and p["status"] != "coming_soon":
            if p.get("amazon_url"):
                faq.append(["Where can I buy it?", "On Amazon. Use the Buy on Amazon button on this page."])
            else:
                faq.append(["Where can I buy it?", "It will be sold on Amazon. The Amazon listing is not live yet; this page will link to it as soon as it is."])
        faq_html = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in faq)
        related = []
        if p.get("guide"):
            g = next(g for g in self.all_guides if g["slug"] == p["guide"])
            related.append(f'<li>Guide: <a href="{root}{self.guide_path(g["slug"])}">{esc(g["title"])}</a></li>')
        for q in self.products:
            if q["slug"] != p["slug"] and q["brand"] == p["brand"] and q["kind"] == p["kind"]:
                related.append(f'<li><a href="{root}{self.product_path(q["slug"])}">{esc(q["short_name"])}</a> ({esc(status_label(q))})</li>')
        related_html = f'<h2>Related</h2><ul>{"".join(related)}</ul>' if related else ""
        samples = [x for x in self.all_printables if x.get("book", {}).get("slug") == p["slug"]]
        if samples:
            related_html = (f'<h2>Printable pages from this book</h2><p>Real puzzles from inside {esc(p["short_name"])}, '
                            f'ready to print, each with its answer page.</p>'
                            f'<ul class="plist">{"".join(self.printable_card(x, root) for x in samples)}</ul>') + related_html
        body = self.product_tpl.substitute(
            crumbs=self.crumbs_html(crumbs, root),
            cover=self.cover_html(p, root),
            kicker=kicker,
            h1=esc(p["title"]),
            subtitle=f'<p class="subtitle">{esc(p["subtitle"])}</p>' if p.get("subtitle") else "",
            status_class=" live" if is_available(p) else "",
            status_label=esc(status_label(p)),
            lines=lines,
            buy=self.buy_html(p),
            inside=inside,
            short_name=esc(p["short_name"]),
            specs=specs,
            faq=faq_html,
            related=related_html,
        )
        graph = [self.org(), self.crumbs_ld(crumbs), self.product_ld(p, url), self.faq_ld(faq)]
        title = f'{p["short_name"]} | {p["brand"]}'
        desc = p["lines"][0] + " " + p["summary"]
        desc = desc if len(desc) <= 300 else desc[:297].rsplit(" ", 1)[0] + "..."
        img = image_rel(p)
        og_extra = ""
        if p["kind"] == "book" and p.get("isbn"):
            og_extra = f'<meta property="book:isbn" content="{esc(p["isbn"])}">'
        self.write(path, body, title, desc, 2, graph,
                   og_type="book" if p["kind"] == "book" else "website",
                   og_image=(self.base + "/" + img) if img else None,
                   og_image_alt=p.get("image_alt") or None, og_extra=og_extra, current="products/",
                   noindex=not listed(p))

    def daily_order(self):
        """The playable puzzles with the kinds interleaved. The puzzle for a date is item (day number) modulo the
        length; site.js and play.js pick it the same way in the visitor's browser."""
        picks = [x for x in self.in_season if x["category"] in PLAYABLE]
        by_kind = [[x for x in picks if x["category"] == cat] for cat, _ in PRINTABLE_GROUPS]
        order = []
        while any(by_kind):
            for lst in by_kind:
                if lst:
                    order.append(lst.pop(0))
        return order

    def stage_html(self, root):
        """The home page opens on a puzzle you can play: today's pick, one click to the other kinds."""
        order = self.daily_order()
        if not order:
            return ""
        entries = []
        for x in order:
            e = {"slug": x["slug"], "kind": x["category"], "name": x["title"].replace("Large Print ", ""), "href": root + self.printable_path(x["slug"]),
                 "pdf": root + "printables/" + x["pdf"], "data": play_data(x)}
            if x["category"] == "logic":
                e["intro"] = detail(x, "The case", "p")
            entries.append(e)
        tabs = []
        for kind in PLAYABLE:
            x = next((y for y in order if y["category"] == kind), None)
            if x:
                label = {"logic": "Mystery"}.get(kind, KIND_LABELS[kind])
                tabs.append(f'<a class="kind" data-kind="{kind}" href="{root}{self.printable_path(x["slug"])}">'
                            f'{glyph(x)}<span>{esc(label)}</span></a>')
        return ('<section class="stage" aria-labelledby="stage-h"><div class="stage-head">'
                '<h1 id="stage-h">Today\u2019s large-print puzzle</h1>'
                '<p class="dateline" data-today-date>A new pick each day</p></div>'
                + self.top_packs()
                + self.holiday_line(root)
                + f'<nav class="kinds" aria-label="Choose a puzzle">{"".join(tabs)}</nav>'
                f'<div id="play" class="play" data-home data-hub="{root}printables/"></div>'
                f'<noscript><p>Playing on screen needs JavaScript. <a href="{root}printables/">Every puzzle also has a page you can print</a>.</p></noscript>'
                + self.under_puzzle()
                + json_script("home-data", entries) + '</section>')

    def under_puzzle(self):
        """Directly under today's puzzle: the bundle, then the free sample."""
        b = self.data.get("printable_bundle")
        if not b or not b.get("sample_url"):
            return ""
        return ('<p class="offer-line">Want another puzzle for tomorrow? Print one from Pack 1 or pick something seasonal from Winter &amp; Holiday.</p>'
                f'<p><a class="btn" href="{esc(b["url"])}" rel="noopener">Get both large-print packs — 150 puzzles for {esc(b["price"])}</a></p>'
                f'<p class="kicker"><a href="{esc(b["sample_url"])}" rel="noopener">Try 6 sample puzzles first ($0)</a></p>')

    def bundle_line(self, campaign):
        """The bundle button with the free sample under it, tagged so Gumroad shows which page sent the visit."""
        b = self.data.get("printable_bundle")
        if not b or not b.get("sample_url"):
            return ""
        tag = lambda u: esc(u.split("?")[0] + "?utm_source=website&utm_medium=link&utm_campaign=" + campaign)
        return (f'<p><a class="btn" href="{tag(b["url"])}" rel="noopener">Get 150 large-print puzzles to print, {esc(b["price"])}</a></p>'
                f'<p class="kicker"><a href="{tag(b["sample_url"])}" rel="noopener">Try 6 sample puzzles first ($0)</a></p>')

    def index_html(self, root):
        cols = []
        for cat, name in PRINTABLE_GROUPS:
            items = [x for x in self.in_season if x["category"] == cat]
            if not items:
                continue
            rows = "".join(
                f'<li><a href="{root}{self.printable_path(x["slug"])}">{glyph(x)}<span><span class="t">{esc(short_title(x))}</span>'
                + (f'<span class="m">{esc(printable_level(x))}</span>' if printable_level(x) else "")
                + '</span></a></li>' for x in items)
            cols.append(f'<div><h3>{esc(name)}</h3><ul class="plist">{rows}</ul></div>')
        return ('<section class="section" aria-labelledby="all-h"><h2 id="all-h">All puzzles</h2>'
                f'<div class="index">{"".join(cols)}</div>'
                f'<p><a href="{root}printables/">Filter by kind or difficulty, or print them</a></p></section>')

    def build_home(self):
        root = self.rel(0)
        books = [p for p in self.products if p["kind"] == "book"]
        guides = "".join(f'<p><a href="{root}{self.guide_path(g["slug"])}">{esc(g["title"])}</a></p>' for g in self.guides)
        body = (
            self.stage_html(root)
            + self.offer_html(root)
            + self.index_html(root)
            + (f'<section class="section"><h2>Large-print puzzle books</h2>{self.shelf(books, root)}'
               f'<p>Gift for a grandchild: <a href="https://www.amazon.com/dp/B0HVJPT7KP" rel="noopener">What If? Science Activity Book</a>, '
               'ages 8 to 12, $9.99 on Amazon.</p></section>' if books else "")
            + '<section class="section"><h2>Running a puzzle hour?</h2>'
              f'<p><a href="{root}activity-directors/">A 15-minute session plan, the Home and Group licenses and printing tips</a>.</p>'
              f'<p>Our puzzles are made by software and every answer is checked by computer. <a href="{root}about/">How we make them</a>.</p>'
            + guides + '</section>'
        )
        website = {"@type": "WebSite", "@id": self.base + "/#website", "name": self.s["name"], "url": self.base + "/",
                   "description": self.s["description"], "publisher": {"@id": self.base + "/#organization"}, "inLanguage": "en"}
        self.write("", body, "Bright Orbit Puzzles | Large-print puzzles for adults: printable packs, pages and books",
                   self.s["description"], 0, [self.org(), website], play=True)

    def build_products_index(self):
        root = self.rel(1)
        crumbs = [("Home", ""), ("Products", "products/")]
        body = (self.crumbs_html(crumbs, root) + "<h1>Puzzle packs and books</h1>"
                + self.packs_section(root)
                + '<h2>Puzzle books</h2><p>'
                + ("" if any(p.get("amazon_url") for p in self.products) else "Our paperbacks are not on Amazon yet. ")
                + 'Each book page shows its status, and a Buy on Amazon button appears there once the book is live.</p>'
                f'<div class="cards">{"".join(self.card(p, root) for p in self.products)}</div>')
        coll = {"@type": "CollectionPage", "name": "Large-print puzzle packs and books", "url": page_url(self.base, "products/"),
                "hasPart": [{"@id": page_url(self.base, self.product_path(p["slug"])) + ("#product" if p["kind"] == "digital" else "#book")} for p in self.products]}
        self.write("products/", body, "Large-print puzzle packs and books | Bright Orbit Puzzles",
                   "Bright Orbit Puzzles products with status and prices: large-print printable puzzle packs on Gumroad, and large-print "
                   "sudoku, word search, variety and logic puzzle books coming to Amazon.",
                   1, [self.org(), self.crumbs_ld(crumbs), coll], current="products/")

    def price_text(self, p):
        if p["kind"] == "digital":
            return " / ".join(f'{o["name"].split(" (")[0]} {money(o["price"])}' for o in p["offers"])
        if p.get("show_price") and p.get("list_price"):
            return f'{p.get("price_label", "List price")} {money(p["list_price"])}'
        return "Not set yet"

    def build_guides(self):
        root1 = self.rel(1)
        crumbs = [("Home", ""), ("Guides", "guides/")]
        items = "".join(f'<li><a href="{root1}{self.guide_path(g["slug"])}">{esc(g["title"])}</a><br>{esc(g["description"])}</li>' for g in self.guides)
        self.write("guides/", self.crumbs_html(crumbs, root1) + f"<h1>Guides</h1><p>Practical, sourced guides for people choosing large-print puzzles.</p><ul>{items}</ul>",
                   "Guides | Bright Orbit Puzzles", "Sourced guides on large-print puzzles: what the point sizes mean, what counts as large print, and what to check before you buy.",
                   1, [self.org(), self.crumbs_ld(crumbs)], current="guides/")
        for g in self.all_guides:
            path = self.guide_path(g["slug"])
            url = page_url(self.base, path)
            root = self.rel(2)
            with open(os.path.join(HERE, g["file"]), encoding="utf-8") as f:
                content = f.read()
            gc = crumbs + [(g["title"], path)]
            cites = "".join(f'<li><a href="{esc(c["url"])}" rel="noopener">{esc(c["name"])}</a></li>' for c in g["citations"])
            # a listed guide links only to listed products; an unlisted guide keeps its own products
            gprods = [s for s in g["products"] if listed(self.by_slug[s]) or not listed(g)]
            prods = "".join(f'<li><a href="{root}{self.product_path(s)}">{esc(self.by_slug[s]["short_name"])}</a> ({esc(status_label(self.by_slug[s]))})</li>' for s in gprods)
            body = (self.crumbs_html(gc, root) + f'<article><p class="kicker">Guide &middot; published {esc(g["published"])}, updated {self.today}</p>'
                    f'<h1>{esc(g["title"])}</h1>{content}'
                    f'<h2>Sources</h2><ul class="sources">{cites}</ul>'
                    + (f'<h2>Related products</h2><ul>{prods}</ul>' if prods else "") + '</article>')
            article = {
                "@type": "Article", "@id": url + "#article", "headline": g["title"], "description": g["description"],
                "datePublished": g["published"], "dateModified": self.today, "inLanguage": "en",
                "author": {"@id": self.base + "/#organization"}, "publisher": {"@id": self.base + "/#organization"},
                "mainEntityOfPage": url, "image": self.base + "/images/og-default.png",
                "citation": [{"@type": "CreativeWork", "name": c["name"], "url": c["url"]} for c in g["citations"]],
            }
            self.write(path, body, f'{g["title"]} | Bright Orbit', g["description"], 2,
                       [self.org(), self.crumbs_ld(gc), article], og_type="article", current="guides/",
                       noindex=not listed(g))

    # -- redirects for renamed products (data: "former_slugs" on a product)
    def build_redirect(self, old_slug, p):
        """Small noindex page at the old product URL that sends visitors (and pins) to the new one."""
        new_url = page_url(self.base, self.product_path(p["slug"]))
        img = image_rel(p)
        og_image = (self.base + "/" + img) if img else self.base + "/images/og-default.png"
        title = f'{p["short_name"]} | {p["brand"]}'
        page = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{esc(title)}</title>'
                '<meta name="robots" content="noindex">'
                f'<meta http-equiv="refresh" content="0; url={esc(new_url)}">'
                f'<link rel="canonical" href="{esc(new_url)}">'
                f'<meta name="description" content="{esc(p["title"])} has a new page address.">'
                f'<meta property="og:title" content="{esc(title)}">'
                f'<meta property="og:url" content="{esc(new_url)}">'
                f'<meta property="og:image" content="{esc(og_image)}">'
                '</head><body>'
                f'<h1>{esc(p["title"])}</h1>'
                f'<p>This page has moved. Go to <a href="{esc(new_url)}">{esc(p["title"])}</a>.</p>'
                f'<script>location.replace({json.dumps(new_url)});</script>'
                '</body></html>\n')
        full = os.path.join(self.out, "products", old_slug, "index.html")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(page)

    # -- Gumroad printable packs (data: "printable_packs" in products.json)
    def pack_cards(self, root):
        packs = self.data.get("printable_packs") or []
        # one link per row (the button); the whole row is its tap area
        cards = "".join(
            f'<div class="card linkcard"><img src="{root}{esc(k["image"])}" width="408" height="528" '
            f'alt="{esc(k["image_alt"])}" loading="lazy"><div>'
            f'<h3>{esc(k["name"])}</h3><p>{esc(k["summary"])}</p>'
            + (f'<p class="price">{" &middot; ".join(esc(t) for t in k["price"])}</p>' if k.get("price") else "")
            + f'<p class="cardbtn"><a class="btn cardlink" href="{esc(k["url"])}" rel="noopener">{esc(k["button"])}</a></p></div></div>' for k in packs)
        return f'<div class="cards">{cards}</div>' if packs else ""

    def packs_section(self, root, heading="h2"):
        """The full list of packs, on the products page."""
        if not self.data.get("printable_packs"):
            return ""
        return (f'<{heading} id="packs">Printable puzzle packs on Gumroad</{heading}>'
                '<p>All three are PDF downloads from Gumroad. Every puzzle was checked by computer.</p>'
                + self.pack_cards(root))

    def offer_html(self, root):
        """The one offer: Pack 1 first, the other two packs as plain links under it."""
        packs = self.data.get("printable_packs") or []
        if not packs:
            return ""
        k = packs[0]
        also = " &middot; ".join(f'<a href="{esc(o["url"])}" rel="noopener">{esc(o["also"])}</a>' for o in packs[1:])
        pages = "".join(f'<img src="{root}{esc(i["src"])}" width="420" height="544" alt="{esc(i["alt"])}" loading="lazy">'
                        for i in k["pages"])
        return (f'<section class="offer" id="packs" aria-labelledby="packs-h"><div class="fan">{pages}</div>'
                f'<div><h2 id="packs-h">{esc(k["offer_heading"])}</h2><p>{esc(k["offer"])}</p>'
                f'<p class="price">{" &middot; ".join(esc(t) for t in k["price"])}</p>'
                f'<p><a class="btn" href="{esc(k["url"])}" rel="noopener">{esc(k["button"])}</a></p>'
                f'<p class="also">Also: {also}</p></div></section>')

    def top_packs(self):
        """One line above the puzzle on the home page: the paid packs, for visitors who came to buy."""
        packs = self.data.get("printable_packs") or []
        if len(packs) < 2:
            return ""
        b = self.data.get("printable_bundle")
        both = (f' &middot; <a href="{esc(b["url"])}" rel="noopener">Both</a> {esc(b["price"])}' if b else "")
        return (f'<p class="top-packs">Print at home: <a href="{esc(packs[0]["url"])}" rel="noopener">90-puzzle pack</a> $4.99'
                f' &middot; <a href="{esc(packs[1]["url"])}" rel="noopener">Winter &amp; Holiday pack</a> $4.99{both}</p>')

    def pack_of(self, x):
        """The printable pack a puzzle without a book points to (x["pack"]["slug"] ends the pack's Gumroad address)."""
        for k in self.data.get("printable_packs") or []:
            if k["url"].endswith("/l/" + x["pack"]["slug"]):
                return k
        raise SystemExit(f"{x['slug']}: unknown pack {x['pack']['slug']}")

    def holiday_printables(self):
        return [x for x in self.in_season if x.get("pack", {}).get("slug") == WINTER_PACK]

    def theme_offer(self, x, root):
        """The one shop link on a theme word search page: Pack 1, tagged with the page's own campaign."""
        k = self.pack_of(x)
        url = k["url"].split("?")[0] + "?utm_source=website&utm_medium=link&utm_campaign=" + x["pack"]["campaign"]
        return (f'<aside class="frombook" aria-label="More large-print puzzles to print">'
                f'<img src="{root}{esc(k["image"])}" width="408" height="528" alt="{esc(k["image_alt"])}" loading="lazy"><div>'
                '<p class="big"><strong>Want more to print? Pack 1 has 90 large-print puzzles, with every answer.</strong></p>'
                f'<p>One is a word search called {esc(x["pack"]["theme"])}, with different words from this page. There are also sudoku, mazes, '
                'cryptograms, word scrambles and number searches.</p>'
                f'<p><a class="btn" href="{esc(url)}" rel="noopener">Get Pack 1 on Gumroad, $4.99</a></p></div></aside>')

    def is_theme(self, x):
        return "campaign" in x.get("pack", {})

    def holiday_line(self, root):
        links = " &middot; ".join(
            f'<a href="{root}{self.printable_path(x["slug"])}">{esc(x["title"].split(":")[0].replace(" Large Print", ""))}</a>'
            for x in self.holiday_printables())
        return f'<p class="top-packs">New Year\u2019s puzzle to print: {links}</p>' if links else ""

    def holiday_block(self, root):
        """Near the top of the printables hub: the holiday puzzles and the pack they point to."""
        items = self.holiday_printables()
        if not items:
            return ""
        k = self.pack_of(items[0])
        return ('<section aria-labelledby="holiday-h"><h2 id="holiday-h">New Year\u2019s puzzle</h2>'
                f'<ul class="plist">{"".join(self.printable_card(x, root) for x in items)}</ul>'
                f'<p>For more, the <a href="{esc(k["url"])}" rel="noopener">Winter &amp; Holiday printable pack</a> has 60 '
                f'large-print winter and holiday puzzles with answers. {esc(k["price"][0])}.</p></section>')

    def offer_line(self, root, x):
        packs = self.data.get("printable_packs") or []
        if not packs:
            return ""
        if self.is_theme(x):
            return self.theme_offer(x, root)
        if "pack" in x:
            k, ask, what = self.pack_of(x), "Want more holiday puzzles to print?", "60 large-print winter and holiday puzzles"
        else:
            k, ask, what = packs[0], "Want more to print?", "90 large-print puzzles"
        return (f'<p class="offer-line">{ask} <a href="{esc(k["url"])}" rel="noopener">{esc(k["button"])}</a>: '
                f'{what} with answers. {esc(k["price"][0])}. <a href="{root}printables/#packs">All packs</a>.</p>')

    # -- printables
    def printable_path(self, slug, answers=False):
        return f"printables/{slug}/" + ("answers/" if answers else "")

    def printable_card(self, x, root):
        """One puzzle as a ruled list row (inside <ul class="plist">); the whole row is the link."""
        href = root + self.printable_path(x["slug"])
        level = printable_level(x)
        meta = (f"{level}. " if level else "") + self.source_text(x)
        return (f'<li data-card data-kind="{esc(x["category"])}" data-level="{esc(level.lower())}" '
                f'data-label="{esc(KIND_LABELS[x["category"]])}"><a href="{href}">{glyph(x)}<span>'
                f'<span class="t">{esc(x["title"])}</span><span class="m">{esc(meta)}</span></span></a></li>')

    def source_text(self, x):
        """Where a puzzle comes from, as the short line in lists and under the page heading."""
        if self.is_theme(x):
            return "Made for this site."
        return "Holiday puzzle." if "pack" in x else f'From {self.by_slug[x["book"]["slug"]]["short_name"]}.'

    def today_html(self, root, heading="h2"):
        """'Today's puzzle' on the printables hub: the page shows a fixed pick; site.js swaps in the pick for
        today's date (chosen in the visitor's browser from this list, so the static page never goes stale)."""
        order = self.daily_order()
        if not order:
            return ""
        data = [{"title": x["title"], "href": root + self.printable_path(x["slug"]) + "#play",
                 "kind": KIND_LABELS[x["category"]], "level": printable_level(x)} for x in order]
        x = order[0]
        first = data[0]
        kicker = first["kind"] + (" &middot; " + esc(first["level"]) if first["level"] else "")
        return (f'<section class="today-line" id="today" aria-labelledby="today-h">'
                f'<{heading} id="today-h" data-today-h>A puzzle to play on screen</{heading}>'
                f'<p class="today-title" data-today-title>{esc(x["title"])}</p>'
                f'<a class="btn" href="{esc(first["href"])}" data-today-link>Play</a>'
                f'<p class="kicker" data-today-kicker>{kicker}</p>'
                + json_script("today-data", data) + '</section>')

    def details_html(self, details, level=2, mark_clues=False):
        out = []
        for d in details:
            out.append(f'<h{level}>{esc(d["h"])}</h{level}>')
            if d.get("p"):
                out.append("".join(f"<p>{esc(t)}</p>" for t in d["p"]))
            if d.get("ul"):
                out.append("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in d["ul"]) + "</ul>")
            if d.get("ol"):
                # on logic pages play.js turns each clue into a tick-off button
                attrs = ' class="clues" id="clues"' if (mark_clues and d["h"] == "Clues") else ""
                out.append(f"<ol{attrs}>" + "".join(f"<li>{esc(t)}</li>" for t in d["ol"]) + "</ol>")
        return "".join(out)

    def from_book_html(self, x, root):
        if self.is_theme(x):        # its pack is already offered beside the print link (offer_line)
            return ""
        if "pack" in x:
            k = self.pack_of(x)
            prices = " &middot; ".join(esc(t) for t in k["price"])
            return (f'<aside class="frombook" aria-label="More holiday puzzles to print">'
                    f'<img src="{root}{esc(k["image"])}" width="408" height="528" alt="{esc(k["image_alt"])}" loading="lazy"><div>'
                    f'<p class="big"><strong>More holiday puzzles: {esc(k["name"])}, '
                    f'<a href="{esc(k["url"])}" rel="noopener">see it on Gumroad</a>.</strong></p>'
                    '<p>60 winter and holiday puzzles with every answer, in large print. The puzzle on this page is an extra '
                    f'one and is not among the 60.</p><p>{prices}</p></div></aside>')
        p = self.by_slug[x["book"]["slug"]]
        href = root + self.product_path(p["slug"])
        thing = "activity" if x["category"] == "kids" else "puzzle"
        return (f'<aside class="frombook" aria-label="The book this {thing} is from">{self.cover_html(p, root, cls="")}<div>'
                f'<p class="big"><strong>This {thing} is from {esc(p["title"])}, <a href="{href}">see inside</a>.</strong></p>'
                f'<p>It is {esc(x["book"]["what"])}. <span class="status{" live" if is_available(p) else ""}">{esc(status_label(p))}</span></p>'
                '</div></aside>')

    def images_html(self, images, root, lazy=False, cls="sheet"):
        lz = ' loading="lazy"' if lazy else ""
        return "".join(f'<figure class="{cls}"><img src="{root}printables/{esc(i["src"])}" width="{i["w"]}" height="{i["h"]}" '
                       f'alt="{esc(i["alt"])}"{lz}></figure>' for i in images)

    def answer_table_html(self, a):
        if not a.get("table"):
            return ""
        t = a["table"]
        head = "".join(f'<th scope="col">{esc(h)}</th>' for h in t["head"])
        rows = "".join('<tr{}>{}</tr>'.format(' class="hot"' if r[0] in t["hot"] else "", "".join(f"<td>{esc(c)}</td>" for c in r)) for r in t["rows"])
        return f'<table class="answer-grid"><caption>Full solution</caption><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'

    def build_printables(self):
        if not self.printables:
            return
        root1 = self.rel(1)
        crumbs = [("Home", ""), ("Printables", "printables/")]
        groups = []
        for cat, name in PRINTABLE_GROUPS:
            items = [x for x in self.in_season if x["category"] == cat]
            if items:
                groups.append(f'<section class="pgroup" data-kind="{cat}" aria-label="{esc(KIND_LABELS[cat])} printables"><h2>{esc(name)}</h2>'
                              f'<ul class="plist">{"".join(self.printable_card(x, root1) for x in items)}</ul></section>')
        body = (self.crumbs_html(crumbs, root1) + "<h1>Large-print puzzles to play or print</h1>"
                + '<p class="lede">Real puzzles from our books, and new ones made for this site. Play one on screen, or print it on '
                'US Letter paper with the answer on its own page. Every answer was checked by computer.</p>'
                + self.bundle_line("printables-top")
                + self.holiday_block(root1)
                + self.today_html(root1)
                + '<div class="filters" id="filters" data-target=".pgroup"></div>'
                + "".join(groups)
                + '<h2>Rather have a printed book?</h2><p>Two large-print paperbacks on Amazon, $13.99 each: '
                  '<a href="https://www.amazon.com/dp/B0HVW9LKJ8" rel="noopener">Garden &amp; Backyard Birds word search</a> '
                  '(100 puzzles in 24-point letters) and '
                  '<a href="https://www.amazon.com/dp/B0HVVWVTN7" rel="noopener">Large Print Sudoku for Adults</a> '
                  '(200 easy-to-medium puzzles, one per page).</p>'
                + self.offer_html(root1)
                + '<h2>How to print</h2><p>Open a puzzle and choose <strong>Print this puzzle</strong> to get the PDF. '
                  'Print at 100% (actual size) on US Letter paper. The answer is on the last page.</p>'
                + f'<p>Printing for a group? See <a href="{root1}activity-directors/">large-print puzzles for activity directors</a> '
                  'for a 15-minute puzzle hour plan, the Group license and printing tips.</p>')
        hub_desc = ("Large print printable puzzles for seniors and adults, with answers: game night, soup, knitting and "
                    "bird word searches, sudoku, logic grids and cryptograms.")
        coll = {"@type": "CollectionPage", "name": "Large Print Printable Puzzles for Seniors and Adults", "description": hub_desc,
                "url": page_url(self.base, "printables/"),
                "hasPart": [{"@id": page_url(self.base, self.printable_path(x["slug"])) + "#printable"} for x in self.in_season]}
        self.write("printables/", body, "Large Print Printable Puzzles for Seniors (with Answers)", hub_desc,
                   1, [self.org(), self.crumbs_ld(crumbs), coll], current="printables/")
        for x in self.all_printables:
            self.build_printable(x)

    def build_printable(self, x):
        path = self.printable_path(x["slug"])
        apath = self.printable_path(x["slug"], answers=True)
        url = page_url(self.base, path)
        root = self.rel(2)
        crumbs = [("Home", ""), ("Printables", "printables/"), (x["title"], path)]
        pdf_href = f'{root}printables/{esc(x["pdf"])}'
        siblings = [y for y in self.in_season if y["category"] == x["category"] and y["slug"] != x["slug"]]
        others = list(siblings)
        if "pack" in x:         # a holiday or theme page links to the others of its own set first
            same = [y for y in self.in_season if y.get("pack", {}).get("slug") == x["pack"]["slug"] and y is not x]
            others = same + [y for y in siblings if y not in same]
        # one page of each other adult puzzle kind, so every puzzle page links across kinds (kids' pages stay separate)
        if x["category"] != "kids":
            for cat, _ in PRINTABLE_GROUPS:
                other = next((y for y in self.in_season if y["category"] == cat), None)
                if cat not in ("kids", x["category"]) and other and other not in others:
                    others.append(other)
        more = "".join(self.printable_card(y, root) for y in others[:6])
        a = x["answer"]
        pd = play_data(x)
        level = printable_level(x)
        about = (f"{level}. " if level else "") + f'{self.source_text(x)} Answer included.'
        intro = "".join(f"<p>{esc(t)}</p>" for t in x["intro"])
        thing = "activity" if x["category"] == "kids" else "puzzle"
        actions = (f'<p class="actions"><a href="{pdf_href}">Print this {thing} (PDF, {x["pdf_pages"]} pages, {x["pdf_kb"]} KB)</a>'
                   f'<a href="answers/">Answer page</a></p>')
        if x["category"] != "kids":
            actions += self.offer_line(root, x)
        play = ""
        if pd:
            # empty without JavaScript; static/play.js builds the on-screen version here from #puzzle-data
            play = (f'<div id="play" class="play" data-kind="{x["category"]}" data-slug="{esc(x["slug"])}" '
                    f'data-pdf="{pdf_href}" data-hub="{root}printables/"></div>' + json_script("puzzle-data", pd))
        # "Show the answer": a native disclosure, works with JavaScript off; its images load only when opened
        reveal = (f'<details class="reveal" id="answer"><summary>Show the answer</summary><div class="reveal-body">'
                  + (f'<p class="lede"><strong>{esc(a["lead"])}</strong></p>' if a.get("lead") else "")
                  + self.answer_table_html(a)
                  + self.images_html(a["images"], root, lazy=True, cls="sheet answer-sheet")
                  + self.details_html(a["details"], level=3)
                  + '<p><a href="answers/">Open the answer on its own page</a></p></div></details>')
        # the printed page is a small preview under a playable puzzle; printing the web page still prints it full size
        playable = x["category"] in PLAYABLE
        sheet = (self.images_html(x["images"], root, lazy=playable, cls="sheet small" if playable else "sheet")
                 + '<p class="note">On paper: print the PDF at 100% (actual size) on US Letter. The answer is on the last page.</p>')
        if x["category"] == "logic":
            # the case, the clues and the question come first, so the on-screen version sits right under them
            main = (self.details_html(x["details"], mark_clues=True) + play + actions + reveal + intro + sheet
                    + self.from_book_html(x, root))
        elif playable:
            # the on-screen puzzle comes first (empty without JavaScript, so the page then reads as before)
            main = (play + actions + reveal + intro + sheet + self.from_book_html(x, root) + self.details_html(x["details"]))
        else:
            main = intro + actions + sheet + reveal + self.from_book_html(x, root) + self.details_html(x["details"])
        body = (self.crumbs_html(crumbs, root) + '<article class="printable">'
                f'<h1>{esc(x["title"])}</h1><p class="kicker">{esc(about)}</p>'
                + main
                + f'<h2>More puzzles</h2><ul class="plist">{more}</ul><p><a href="{root}printables/">All puzzles</a></p>'
                + ('' if x["category"] == "kids" else
                   f'<p>Running puzzle time for a group? See <a href="{root}activity-directors/">Large-print puzzles for activity directors</a>.</p>')
                + '</article>')
        work = {"@type": "CreativeWork", "@id": url + "#printable", "name": x["title"], "description": x["description"], "url": url,
                "image": self.base + "/printables/" + x["images"][0]["src"], "inLanguage": "en",
                "publisher": {"@id": self.base + "/#organization"},
                "associatedMedia": {"@type": "MediaObject", "contentUrl": self.base + "/printables/" + x["pdf"], "encodingFormat": "application/pdf"}}
        if "book" in x:
            work["isBasedOn"] = {"@id": page_url(self.base, self.product_path(x["book"]["slug"])) + "#book"}
        self.write(path, body, x.get("seo_title") or f'{x["title"]} | Printable | Bright Orbit', x["description"], 2,
                   [self.org(), self.crumbs_ld(crumbs), work], og_image=self.base + "/printables/" + x["images"][0]["src"],
                   og_image_alt=x["images"][0]["alt"], current="printables/", noindex=x not in self.printables,
                   play=bool(pd))
        # answer page (kept out of search results so it doesn't compete with the puzzle page)
        aroot = self.rel(3)
        acrumbs = crumbs + [("Answer", apath)]
        lead = f'<p class="lede"><strong>{esc(a["lead"])}</strong></p>' if a.get("lead") else ""
        table = self.answer_table_html(a)
        abody = (self.crumbs_html(acrumbs, aroot) + '<article class="printable">'
                 f'<p class="kicker">Answer</p><h1>{esc(a["h1"])}</h1>{lead}{table}'
                 + self.images_html(a["images"], aroot)
                 + self.details_html(a["details"])
                 + f'<p class="actions"><a class="btn alt" href="../">Back to the puzzle</a><a class="btn" href="{aroot}printables/{esc(x["pdf"])}">Print this puzzle (PDF)</a></p>'
                 + (self.offer_line(aroot, x) if x["category"] != "kids" else "")
                 + self.from_book_html(x, aroot) + '</article>')
        self.write(apath, abody, f'Answer: {x["title"]} | Bright Orbit', a["description"], 3,
                   [self.org(), self.crumbs_ld(acrumbs)], og_image=self.base + "/printables/" + a["images"][0]["src"],
                   og_image_alt=a["images"][0]["alt"], current="printables/", noindex=True)

    AD_TITLE = "Large-Print Puzzles for Activity Directors and Group Leaders"
    AD_DESC = ("Large-print puzzles for activity directors and group leaders: a December holiday puzzle hour plan, "
               "the Home and Group licenses explained, prices, and printing tips.")

    def build_activity_directors(self):
        path = "activity-directors/"
        root = self.rel(1)
        crumbs = [("Home", ""), ("Activity Directors", path)]
        with open(os.path.join(HERE, "content", "activity-directors.html"), encoding="utf-8") as f:
            content = f.read().replace("@@root@@", root)
        url = page_url(self.base, path)
        body = (self.crumbs_html(crumbs, root) + '<article><p class="kicker">For activity directors, caregivers and group leaders</p>'
                f'<h1>{esc(self.AD_TITLE)}</h1>{content}</article>')
        page = {"@type": "WebPage", "@id": url + "#webpage", "name": self.AD_TITLE, "description": self.AD_DESC, "url": url,
                "inLanguage": "en", "dateModified": self.today, "publisher": {"@id": self.base + "/#organization"},
                "audience": {"@type": "Audience", "audienceType": "Activity directors, caregivers and group leaders for adults 50 and over"}}
        self.write(path, body, f"{self.AD_TITLE} | Bright Orbit", self.AD_DESC, 1,
                   [self.org(), self.crumbs_ld(crumbs), page], current=path)

    def build_about(self):
        root = self.rel(1)
        crumbs = [("Home", ""), ("About", "about/")]
        with open(os.path.join(HERE, "content", "about.html"), encoding="utf-8") as f:
            content = f.read()
        about = {"@type": "AboutPage", "name": "About Bright Orbit", "url": page_url(self.base, "about/"),
                 "about": {"@id": self.base + "/#organization"}}
        self.write("about/", self.crumbs_html(crumbs, root) + content, "About Bright Orbit Puzzles | How our puzzles are made",
                   "Bright Orbit Puzzles is a small independent publisher of large-print puzzles. Our puzzles are generated and checked by software; here is how, and what we check.",
                   1, [self.org(), self.crumbs_ld(crumbs), about], current="about/")

    def build_go(self):
        """Short address shown at the end of our videos on every platform: /go. Counted like any page; not indexed."""
        b = self.data.get("printable_bundle")
        if not b:
            return
        root = self.rel(1)
        tag = lambda u: esc(u.split("?")[0] + "?utm_source=video&utm_medium=typed-address&utm_campaign=video-go")
        body = ('<h1>150 large-print puzzles to print at home</h1>'
                '<p class="lede">Word search, sudoku, word scramble, mazes, number search and cryptograms: 25 of each, with answers. '
                'US Letter and A4 PDFs, nothing shipped.</p>'
                f'<p><a class="btn" href="{tag(b["url"])}" rel="noopener">Get all 150 puzzles, {esc(b["price"])}</a></p>'
                f'<p class="kicker"><a href="{tag(b["sample_url"])}" rel="noopener">Try 6 sample puzzles first ($0)</a></p>'
                f'<p><img src="{root}images/bundle-inside-word-search.png" width="1020" height="1320" '
                'alt="A real large-print word search page from the bundle." style="max-width:420px;width:100%;height:auto"></p>'
                f'<p>Gumroad handles payment and the download. Or <a href="{root}printables/">play a large-print puzzle on this site</a>.</p>')
        self.write("go/", body, "150 Large-Print Puzzles to Print at Home | Bright Orbit",
                   "150 large-print puzzles to print at home, with answers.", 1, [self.org()], noindex=True)

    def build_404(self):
        root = self.base + "/"
        body = f'<h1>Page not found</h1><p>Try the <a href="{root}">home page</a> or the <a href="{root}products/">list of products</a>.</p>'
        self.write("404.html", body, "Page not found | Bright Orbit", "This page does not exist.", 0,
                   [self.org()], noindex=True, absolute_root=True)

    # -- machine-readable files
    def write_text(self, name, text):
        with open(os.path.join(self.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def build_sitemap(self):
        urls = "".join(f"  <url><loc>{esc(page_url(self.base, p))}</loc><lastmod>{self.today}</lastmod></url>\n" for p in self.pages)
        self.write_text("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')

    def build_robots(self):
        bots = ["Googlebot", "Bingbot", "Google-Extended", "GPTBot", "OAI-SearchBot", "ChatGPT-User",
                "ClaudeBot", "Claude-SearchBot", "Claude-User", "PerplexityBot", "Perplexity-User", "Applebot"]
        lines = ["# Bright Orbit: everything here is public. All crawlers, including search and AI crawlers, are welcome.", ""]
        for b in bots:
            lines += [f"User-agent: {b}", "Allow: /", ""]
        lines += ["User-agent: *", "Allow: /", "", f"Sitemap: {self.base}/sitemap.xml", ""]
        self.write_text("robots.txt", "\n".join(lines))

    def product_line(self, p):
        url = page_url(self.base, self.product_path(p["slug"]))
        bits = [status_label(p)]
        if p["kind"] == "digital":
            bits.append(self.price_text(p))
            bits.append(f"buy: {p['gumroad_url']}")
        else:
            if p.get("show_price") and p.get("list_price"):
                bits.append(self.price_text(p))
            bits.append(f"buy: {p['amazon_url']}" if p.get("amazon_url") else "Coming soon to Amazon")
            if p.get("isbn"):
                bits.append(f"ISBN-13 {p['isbn']}")
            if p.get("asin"):
                bits.append(f"ASIN {p['asin']}")
        return f"- [{p['short_name']}]({url}): {p['summary']} ({'; '.join(bits)})"

    def build_llms(self):
        s = self.s
        L = [f"# {s['name']}", "", f"> {s['description']}", "",
             f"Base URL: {self.base}/", "",
             "Bright Orbit Puzzles makes large-print puzzles for adults 50 and over and for activity directors: printable puzzle packs sold on Gumroad, printable puzzle pages on this site, and large-print puzzle books coming to Amazon.",
             "Puzzles are generated by seeded software and checked by separate solver programs.",
             "Status words used on this site: 'Submitted to Amazon, in review' and 'Launching soon' mean the book is not yet on sale; 'Coming soon' means it is still being prepared. No product has customer reviews or ratings yet.",
             f"Last updated: {self.today}.", "", "## Products", ""]
        L += [self.product_line(p) for p in self.products]
        if self.printables:
            L += ["", "## Printables", "",
                  f"Real puzzles from the books, and holiday and everyday-theme puzzles made for this site, as printable US Letter pages, each with an answer page and a PDF. Index: {page_url(self.base, 'printables/')}", ""]
            L += [f"- [{x['title']}]({page_url(self.base, self.printable_path(x['slug']))}): {x['description']}" for x in self.printables]
        for k in self.data.get("printable_packs") or []:
            if "free" in k["url"]:   # the sample's Gumroad address contains a word this site does not use; link via the page instead
                L.append(f"- {k['name']} (Gumroad; linked from {page_url(self.base, 'printables/')}#packs): {k['summary']}")
            else:
                L.append(f"- [{k['name']}]({k['url']}): {k['summary']}")
        L += ["", "## For activity directors and group leaders", "",
              f"- [{self.AD_TITLE}]({page_url(self.base, 'activity-directors/')}): {self.AD_DESC} "
              "Pack 1 and the Winter & Holiday pack each cost $4.99 (Home license) or $14.99 (Group license: unlimited printed copies for one group at one location)."]
        L += ["", "## Guides", ""]
        L += [f"- [{g['title']}]({page_url(self.base, self.guide_path(g['slug']))}): {g['description']}" for g in self.guides]
        L += ["", "## About", "",
              f"- [About Bright Orbit]({page_url(self.base, 'about/')}): who we are, how our puzzles are made and checked, and what we do not claim.",
              f"- [Full product details as plain text]({self.base}/llms-full.txt): every specification and FAQ answer on this site.", ""]
        self.write_text("llms.txt", "\n".join(L))

        F = [f"# {s['name']}: full product details", "", f"> {s['description']}", "",
             f"Source: {self.base}/ (each section links to its page). Last updated: {self.today}.", ""]
        for p in self.products:
            url = page_url(self.base, self.product_path(p["slug"]))
            F += [f"## {p['title']}", ""]
            if p.get("subtitle"):
                F += [f"Subtitle: {p['subtitle']}", ""]
            F += [f"Page: {url}", f"Imprint: {p['brand']}", f"Status: {status_label(p)}"]
            if p["kind"] == "digital":
                F += [f"Price: {self.price_text(p)}", f"Buy: {p['gumroad_url']}"]
                fc = p.get("founding_code") or {}
                if fc.get("active"):
                    F.append(f"Discount: {fc['text']}")
            else:
                if p.get("show_price") and p.get("list_price"):
                    F.append(f"Price: {self.price_text(p)} (Amazon sets the final selling price)")
                F.append(f"Buy: {p['amazon_url']}" if p.get("amazon_url") else "Buy: Coming soon to Amazon")
            F += ["", " ".join(p["lines"]), "", p["summary"], "", "What's inside:"]
            F += [f"- {x}" for x in p["whats_inside"]]
            F += ["", "Specifications:"] + [f"- {k}: {v}" for k, v in p["specs"]]
            if p.get("isbn") and not any(k.startswith("ISBN") for k, _ in p["specs"]):
                F.append(f"- ISBN-13: {p['isbn']}")
            if p.get("asin"):
                F.append(f"- ASIN: {p['asin']}")
            F += ["", "FAQ:"]
            for q, a in p["faq"]:
                F += [f"Q: {q}", f"A: {a}"]
            F.append("")
        F += ["## Guides", ""]
        for g in self.guides:
            with open(os.path.join(HERE, g["file"]), encoding="utf-8") as f:
                txt = strip_tags(self.resolve_tokens(f.read(), self.base + "/"))
            F += [f"### {g['title']}", "", f"Page: {page_url(self.base, self.guide_path(g['slug']))}", "", txt, "", "Sources:"]
            F += [f"- {c['name']}: {c['url']}" for c in g["citations"]]
            F.append("")
        self.write_text("llms-full.txt", "\n".join(F))

    def build_indexnow_key(self):
        key = self.s["indexnow_key"]
        self.write_text(f"{key}.txt", key)

    # -- static pages (static/*.html are copied as they are, then these markers are filled in)
    VISITS_OFF = ('<li id="visits">The site has no sign-up forms, no cookies, no visit counter, no analytics and no advertising '
                  'trackers. Playing a puzzle on screen sends nothing anywhere.</li>')
    VISITS_ON = ('<li>The site has no sign-up forms, no cookies and no advertising trackers.</li>'
                 '<li id="visits">We count visits with GoatCounter, a visit counter that sets no cookies. For each page view it '
                 'records the page address, the site you came from, and your browser type, screen size and country. It also '
                 'counts clicks on our links to Gumroad and Amazon, so we can see which pages lead to the shops, and, when you play '
                 'a puzzle on screen, one "played" and one "solved" count for that puzzle page, with nothing about you or your '
                 'answers. Your IP address '
                 'is used only to tell visits apart and find the country; GoatCounter does not store it. We see totals, not '
                 'people. If your browser sends a Do Not Track or Global Privacy Control signal, nothing is counted.</li>')

    def finish_static_pages(self):
        marker = "<!--@@visit-counting@@-->"
        for dp, _, fns in os.walk(self.out):
            for fn in fns:
                if not fn.endswith(".html"):
                    continue
                full = os.path.join(dp, fn)
                with open(full, encoding="utf-8") as f:
                    raw = f.read()
                if marker in raw:
                    raw = raw.replace(marker, self.VISITS_ON if self.gc_code else self.VISITS_OFF)
                    with open(full, "w", encoding="utf-8", newline="\n") as f:
                        f.write(raw)

    # -- visit counter (GoatCounter). Nothing at all is added unless site.goatcounter holds a site code.
    STORE_LINK = re.compile(r'<a\s[^>]*\bhref="(https://(?:[a-z0-9-]+\.)?(?:gumroad\.com|amazon\.com|amzn\.to)/[^"]*)"[^>]*>', re.I)

    def counter_snippet(self):
        return ('<!-- Visit counter: GoatCounter, no cookies. What it counts: privacy.html#visits -->\n'
                '<script>window.goatcounter={no_onload:navigator.doNotTrack==="1"||window.doNotTrack==="1"'
                '||navigator.globalPrivacyControl===true}</script>\n'
                f'<script data-goatcounter="https://{self.gc_code}.goatcounter.com/count" async '
                'src="https://gc.zgo.at/count.js"></script>\n')

    @staticmethod
    def click_name(url):
        """Event name for a click on a shop link: gumroad-<product> or amazon-<ASIN>."""
        u = re.sub(r"[?#].*$", "", url)
        if "gumroad.com" in u:
            m = re.search(r"/l/([A-Za-z0-9_-]+)", u)
            return "gumroad-" + (m.group(1) if m else "store")
        m = re.search(r"/dp/([A-Z0-9]{10})", u)
        return "amazon-" + (m.group(1) if m else "link")

    def add_visit_counter(self):
        if not self.gc_code:
            return 0
        tagged = 0
        for dp, _, fns in os.walk(self.out):
            for fn in fns:
                if not fn.endswith(".html"):
                    continue
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, self.out).replace(os.sep, "/")
                if rel.startswith("google") and "/" not in rel:
                    continue        # Search Console verification file, not a page
                with open(full, encoding="utf-8") as f:
                    raw = f.read()
                if 'http-equiv="refresh"' in raw or "</body>" not in raw:
                    continue        # redirect pages for renamed products: the page they send you to is counted
                page = "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)

                def tag(m, page=page):
                    a = m.group(0)
                    if "data-goatcounter-click" in a:
                        return a
                    name = self.click_name(m.group(1))
                    shop = "Gumroad" if name.startswith("gumroad") else "Amazon"
                    return (a[:-1] + f' data-goatcounter-click="{esc(name)}" data-goatcounter-title="{shop} link: '
                            f'{esc(name.split("-", 1)[1])}" data-goatcounter-referrer="{esc(page)}">')
                raw = self.STORE_LINK.sub(tag, raw)
                i = raw.rfind("</body>")
                raw = raw[:i] + self.counter_snippet() + raw[i:]
                with open(full, "w", encoding="utf-8", newline="\n") as f:
                    f.write(raw)
                tagged += 1
        return tagged

    # -- main
    def build(self):
        if os.path.isdir(self.out):
            shutil.rmtree(self.out)
        os.makedirs(self.out)
        static = os.path.join(HERE, "static")
        for name in os.listdir(static):
            src = os.path.join(static, name)
            dst = os.path.join(self.out, name)
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
        self.write_text(".nojekyll", "")
        if self.s.get("custom_domain"):
            self.write_text("CNAME", self.s["custom_domain"] + "\n")
        self.build_home()
        self.build_products_index()
        for p in self.all_products:
            self.build_product(p)
            for old in p.get("former_slugs", []):
                self.build_redirect(old, p)
        self.build_printables()
        self.build_guides()
        self.build_activity_directors()
        self.build_about()
        self.build_go()
        self.build_404()
        self.build_sitemap()
        self.build_robots()
        self.build_llms()
        self.build_indexnow_key()
        self.finish_static_pages()
        tagged = self.add_visit_counter()
        print(f"Built {len(self.pages)} indexable pages + 404 into {self.out}")
        print(f"Base URL: {self.base}")
        if self.gc_code:
            print(f"Visit counter ON: GoatCounter site code '{self.gc_code}', tag on {tagged} pages")
        else:
            print("Visit counter OFF (no GoatCounter code set): no counting script on any page")
        if "REPLACE-ME" in self.base:
            print("WARNING: base_url is still the placeholder. Run: py build.py --base-url https://<final-domain>")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", help="final site address, e.g. https://name.github.io (saved to products.json)")
    ap.add_argument("--set", nargs="+", action="append", default=[], metavar=("SLUG", "KEY=VALUE"),
                    help="set fields on a product (or 'site') and save, e.g. --set <slug> asin=B0... amazon_url=https://...")
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--no-save", action="store_true",
                    help="apply --set / --base-url for this build only; do not write them to data/products.json")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="date used for lastmod/updated")
    args = ap.parse_args()

    data = load()
    changed = False
    if args.base_url:
        data["site"]["base_url"] = args.base_url.rstrip("/")
        changed = True
    if args.set:
        apply_sets(data, args.set)
        changed = True
    if not data["site"].get("indexnow_key"):
        data["site"]["indexnow_key"] = secrets.token_hex(16)
        changed = True
        print("Generated a new IndexNow key.")
    if changed and args.no_save:
        print("--no-save: settings used for this build only; data/products.json not changed")
    elif changed:
        save(data)
    Site(data, args.out, args.date).build()


if __name__ == "__main__":
    main()
