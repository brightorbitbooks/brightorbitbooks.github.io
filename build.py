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
PRINTABLE_GROUPS = [
    ("wordsearch", "Large print word search printables for seniors and adults"),
    ("sudoku", "Large print sudoku printables: daily and hard"),
    ("logic", "Mystery logic grid puzzles to print: cozy, no murder, answers included"),
    ("cryptogram", "Cryptogram printables for adults"),
    ("kids", "Science activities for kids 8-12"),
]
OUT_DEFAULT = os.path.join(HERE, "docs")

STATUS_LABELS = {
    "in_review": "Submitted to Amazon, in review",
    "launching_soon": "Launching soon",
    "coming_soon": "Coming soon",
    "live": "Available now",
}
SECTION_ORDER = [
    ("Available now", lambda p: p["kind"] == "digital" or p.get("amazon_url")),
    ("Books coming soon to Amazon", lambda p: p["kind"] == "book" and p["status"] in ("in_review", "launching_soon") and not p.get("amazon_url")),
    ("In preparation", lambda p: p["status"] == "coming_soon" and not p.get("amazon_url")),
]

esc = lambda s: html.escape(str(s), quote=True)


# ----------------------------------------------------------------------------- data

def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def load_printables():
    """data/printables.json is written by the marketing printables generator (real puzzles from the books,
    rendered to static/printables/). The site builds without it."""
    if not os.path.exists(PRINTABLES):
        return []
    with open(PRINTABLES, encoding="utf-8") as f:
        return json.load(f)["printables"]


def save(data):
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def coerce(v):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    return v


def apply_sets(data, sets):
    by_slug = {p["slug"]: p for p in data["products"]}
    for item in sets:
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
            obj[last] = coerce(v)
            print(f"set {slug}.{k} = {v!r}")


# ----------------------------------------------------------------------------- helpers

def page_url(base, path):
    return base + "/" + path


def is_available(p):
    if p["kind"] == "digital":
        return bool(p.get("gumroad_url"))
    return bool(p.get("amazon_url"))


def status_label(p):
    if p["kind"] == "book" and p.get("amazon_url"):
        return "Available on Amazon"
    return STATUS_LABELS[p["status"]]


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


class Site:
    def __init__(self, data, out, today):
        self.data = data
        self.s = data["site"]
        self.base = self.s["base_url"].rstrip("/")
        self.out = out
        self.today = today
        self.products = data["products"]
        self.by_slug = {p["slug"]: p for p in self.products}
        self.guides = data["guides"]
        self.printables = load_printables()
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
            "alternateName": [b["name"] for b in s["brands"] if b["name"] != s["name"]],
            "url": self.base + "/",
            "logo": {"@type": "ImageObject", "url": self.base + "/images/logo.png", "width": 512, "height": 512},
            "description": s["description"],
            "sameAs": s.get("same_as", []),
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
    def nav(self, root, current):
        items = [("Products", "products/")]
        if self.printables:
            items.append(("Printables", "printables/"))
        items += [("Activity Directors", "activity-directors/"), ("Guides", "guides/"), ("About", "about/")]
        out = []
        for name, path in items:
            cur = ' aria-current="page"' if current == path else ""
            out.append(f'<a href="{root}{path}"{cur}>{name}</a>')
        return "".join(out)

    def write(self, path, body, title, description, depth, graph, og_type="website", og_image=None,
              og_image_alt=None, og_extra="", current="", noindex=False, absolute_root=False):
        root = (self.base + "/") if absolute_root else self.rel(depth)
        canonical = page_url(self.base, path)
        ver = []
        if self.s.get("google_site_verification"):
            ver.append(f'<meta name="google-site-verification" content="{esc(self.s["google_site_verification"])}">')
        if self.s.get("bing_msvalidate"):
            ver.append(f'<meta name="msvalidate.01" content="{esc(self.s["bing_msvalidate"])}">')
        if self.s.get("pinterest_domain_verify"):
            ver.append(f'<meta name="p:domain_verify" content="{esc(self.s["pinterest_domain_verify"])}">')
        page =self.base_tpl.substitute(
            title=esc(title),
            description=esc(description),
            canonical=esc(canonical),
            verification="\n".join(ver),
            og_type=og_type,
            og_title=esc(title),
            og_image=esc(og_image or (self.base + "/images/og-default.png")),
            og_image_alt=esc(og_image_alt or "Bright Orbit: puzzle books, a kids' science book and creator tools"),
            og_extra=og_extra,
            root=root,
            jsonld=jsonld_block(graph),
            nav=self.nav(root, current),
            band="Large-print puzzle books &middot; Kids' science &middot; Tools for explainer creators",
            body=self.resolve_tokens(body, root),
            updated=self.today,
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
        href = root + self.product_path(p["slug"])
        return (f'<div class="card">{self.cover_html(p, root, cls="")}<div class="body">'
                f'<h3><a href="{href}">{esc(p["short_name"])}</a></h3>'
                f'<p><span class="status{" live" if is_available(p) else ""}">{esc(status_label(p))}</span></p>'
                f'<p>{esc(p["summary"])}</p></div></div>')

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
            g = next(g for g in self.guides if g["slug"] == p["guide"])
            related.append(f'<li>Guide: <a href="{root}{self.guide_path(g["slug"])}">{esc(g["title"])}</a></li>')
        for q in self.products:
            if q["slug"] != p["slug"] and q["brand"] == p["brand"] and q["kind"] == p["kind"]:
                related.append(f'<li><a href="{root}{self.product_path(q["slug"])}">{esc(q["short_name"])}</a> ({esc(status_label(q))})</li>')
        related_html = f'<h2>Related</h2><ul>{"".join(related)}</ul>' if related else ""
        samples = [x for x in self.printables if x["book"]["slug"] == p["slug"]]
        if samples:
            related_html = (f'<h2>Printable pages from this book</h2><p>Real puzzles from inside {esc(p["short_name"])}, '
                            f'ready to print, each with its answer page.</p>'
                            f'<div class="grid">{"".join(self.printable_card(x, root) for x in samples)}</div>') + related_html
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
                   og_image_alt=p.get("image_alt") or None, og_extra=og_extra, current="products/")

    def build_home(self):
        root = self.rel(0)
        sections = []
        used = set()
        for name, pred in SECTION_ORDER:
            items = [p for p in self.products if p["slug"] not in used and pred(p)]
            if not items:
                continue
            used.update(p["slug"] for p in items)
            sections.append(f'<h2>{esc(name)}</h2><div class="grid">{"".join(self.card(p, root) for p in items)}</div>')
        guides = "".join(f'<li><a href="{root}{self.guide_path(g["slug"])}">{esc(g["title"])}</a>: {esc(g["description"])}</li>' for g in self.guides)
        printables = ""
        if self.printables:
            picks = [next(x for x in self.printables if x["category"] == cat) for cat, _ in PRINTABLE_GROUPS
                     if any(x["category"] == cat for x in self.printables)]
            printables = ('<h2>Printable puzzles</h2><p>Try a real puzzle from our books before you buy one: '
                          'large print word searches, a Daily Large Print Sudoku series, hard sudoku, mystery logic grid puzzles, a cryptogram and a kids\' '
                          f'science experiment, each with its answer. <a href="{root}printables/">See all printables</a>.</p>'
                          f'<div class="grid">{"".join(self.printable_card(x, root) for x in picks)}</div>'
                          + self.packs_section(root, "h3"))
        body = (
            '<div class="intro-hero"><h1>Bright Orbit</h1>'
            f'<p>{esc(self.s["description"])} Every product page lists the exact specifications, '
            'how the product was made, and where to buy it.</p></div>'
            + "".join(sections)
            + printables
            + f'<h2>Guides</h2><ul>{guides}</ul>'
            + '<h2>About us</h2><p>Bright Orbit is a small independent publisher. Our products are made with AI assistance, '
              f'and our puzzles are generated and checked by software. <a href="{root}about/">Read how we make them</a>.</p>'
        )
        website = {"@type": "WebSite", "@id": self.base + "/#website", "name": self.s["name"], "url": self.base + "/",
                   "description": self.s["description"], "publisher": {"@id": self.base + "/#organization"}, "inLanguage": "en"}
        self.write("", body, "Bright Orbit | Large-print puzzle books, kids' science and creator tools",
                   self.s["description"], 0, [self.org(), website])

    def build_products_index(self):
        root = self.rel(1)
        crumbs = [("Home", ""), ("Products", "products/")]
        rows = "".join(
            f'<tr><td><a href="{root}{self.product_path(p["slug"])}">{esc(p["short_name"])}</a></td>'
            f'<td>{esc(p["brand"])}</td><td>{esc(status_label(p))}</td>'
            f'<td>{esc(self.price_text(p))}</td></tr>' for p in self.products)
        body = (self.crumbs_html(crumbs, root) + "<h1>All Bright Orbit products</h1>"
                f'<div class="grid">{"".join(self.card(p, root) for p in self.products)}</div>'
                '<h2>At a glance</h2><table><caption>Products, imprints, status and prices</caption>'
                '<thead><tr><th scope="col">Product</th><th scope="col">Imprint</th><th scope="col">Status</th><th scope="col">Price</th></tr></thead>'
                f'<tbody>{rows}</tbody></table>')
        coll = {"@type": "CollectionPage", "name": "All Bright Orbit products", "url": page_url(self.base, "products/"),
                "hasPart": [{"@id": page_url(self.base, self.product_path(p["slug"])) + ("#product" if p["kind"] == "digital" else "#book")} for p in self.products]}
        self.write("products/", body, "All products | Bright Orbit",
                   "Every Bright Orbit product with its status and price: large-print sudoku, word search and variety puzzle books, a kids' science activity book and a Claude Code skill pack.",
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
        self.write("guides/", self.crumbs_html(crumbs, root1) + f"<h1>Guides</h1><p>Practical, sourced guides for the people who buy our products.</p><ul>{items}</ul>",
                   "Guides | Bright Orbit", "Sourced guides on large-print puzzle books, kids' science activity books and fact-checking explainer videos.",
                   1, [self.org(), self.crumbs_ld(crumbs)], current="guides/")
        for g in self.guides:
            path = self.guide_path(g["slug"])
            url = page_url(self.base, path)
            root = self.rel(2)
            with open(os.path.join(HERE, g["file"]), encoding="utf-8") as f:
                content = f.read()
            gc = crumbs + [(g["title"], path)]
            cites = "".join(f'<li><a href="{esc(c["url"])}" rel="noopener">{esc(c["name"])}</a></li>' for c in g["citations"])
            prods = "".join(f'<li><a href="{root}{self.product_path(s)}">{esc(self.by_slug[s]["short_name"])}</a> ({esc(status_label(self.by_slug[s]))})</li>' for s in g["products"])
            body = (self.crumbs_html(gc, root) + f'<article><p class="kicker">Guide &middot; published {esc(g["published"])}, updated {self.today}</p>'
                    f'<h1>{esc(g["title"])}</h1>{content}'
                    f'<h2>Sources</h2><ul class="sources">{cites}</ul>'
                    f'<h2>Related products</h2><ul>{prods}</ul></article>')
            article = {
                "@type": "Article", "@id": url + "#article", "headline": g["title"], "description": g["description"],
                "datePublished": g["published"], "dateModified": self.today, "inLanguage": "en",
                "author": {"@id": self.base + "/#organization"}, "publisher": {"@id": self.base + "/#organization"},
                "mainEntityOfPage": url, "image": self.base + "/images/og-default.png",
                "citation": [{"@type": "CreativeWork", "name": c["name"], "url": c["url"]} for c in g["citations"]],
            }
            self.write(path, body, f'{g["title"]} | Bright Orbit', g["description"], 2,
                       [self.org(), self.crumbs_ld(gc), article], og_type="article", current="guides/")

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
        cards = "".join(
            f'<div class="card"><a href="{esc(k["url"])}" rel="noopener"><img src="{root}{esc(k["image"])}" width="408" height="528" '
            f'alt="{esc(k["image_alt"])}" loading="lazy"></a><div class="body">'
            f'<h3><a href="{esc(k["url"])}" rel="noopener">{esc(k["name"])}</a></h3><p>{esc(k["summary"])}</p>'
            + (f'<p class="price">{"<br>".join(esc(t) for t in k["price"])}</p>' if k.get("price") else "")
            + f'<p><a class="btn" href="{esc(k["url"])}" rel="noopener">{esc(k["button"])}</a></p></div></div>' for k in packs)
        return f'<div class="grid">{cards}</div>' if packs else ""

    def packs_section(self, root, heading="h2"):
        if not self.data.get("printable_packs"):
            return ""
        return (f'<{heading} id="packs">Printable puzzle packs on Gumroad</{heading}>'
                '<p>Want a whole stack to print? Pack 1 has 90 large-print puzzles in six kinds, the Winter &amp; Holiday pack has 60 winter and '
                'holiday puzzles in the same six kinds, and the 6-puzzle sample has the first six puzzles of Pack 1, one of each kind. '
                'All three are PDF downloads from Gumroad. They were made with AI and every puzzle was checked by computer.</p>'
                + self.pack_cards(root))

    # -- printables
    def printable_path(self, slug, answers=False):
        return f"printables/{slug}/" + ("answers/" if answers else "")

    def printable_card(self, x, root):
        href = root + self.printable_path(x["slug"])
        book = self.by_slug[x["book"]["slug"]]
        return (f'<div class="card"><a href="{href}"><img src="{root}printables/{esc(x["thumb"])}" width="408" height="528" '
                f'alt="{esc(x["images"][0]["alt"])}" loading="lazy"></a><div class="body">'
                f'<h3><a href="{href}">{esc(x["title"])}</a></h3>'
                f'<p>From {esc(book["short_name"])}. Answer included.</p></div></div>')

    def details_html(self, details):
        out = []
        for d in details:
            out.append(f'<h2>{esc(d["h"])}</h2>')
            if d.get("p"):
                out.append("".join(f"<p>{esc(t)}</p>" for t in d["p"]))
            if d.get("ul"):
                out.append("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in d["ul"]) + "</ul>")
            if d.get("ol"):
                out.append("<ol>" + "".join(f"<li>{esc(t)}</li>" for t in d["ol"]) + "</ol>")
        return "".join(out)

    def from_book_html(self, x, root):
        p = self.by_slug[x["book"]["slug"]]
        href = root + self.product_path(p["slug"])
        thing = "activity" if x["category"] == "kids" else "puzzle"
        return (f'<aside class="frombook" aria-label="The book this {thing} is from">{self.cover_html(p, root, cls="")}<div>'
                f'<p class="big"><strong>This {thing} is from {esc(p["title"])}, <a href="{href}">see inside</a>.</strong></p>'
                f'<p>It is {esc(x["book"]["what"])}. <span class="status{" live" if is_available(p) else ""}">{esc(status_label(p))}</span></p>'
                '</div></aside>')

    def images_html(self, images, root):
        return "".join(f'<figure class="sheet"><img src="{root}printables/{esc(i["src"])}" width="{i["w"]}" height="{i["h"]}" '
                       f'alt="{esc(i["alt"])}"></figure>' for i in images)

    def build_printables(self):
        if not self.printables:
            return
        root1 = self.rel(1)
        crumbs = [("Home", ""), ("Printables", "printables/")]
        groups = []
        for cat, name in PRINTABLE_GROUPS:
            items = [x for x in self.printables if x["category"] == cat]
            if items:
                groups.append(f'<h2>{esc(name)}</h2><div class="grid">{"".join(self.printable_card(x, root1) for x in items)}</div>')
        body = (self.crumbs_html(crumbs, root1) + "<h1>Large Print Printable Puzzles for Seniors and Adults</h1>"
                '<p class="lede">Real puzzles from our books, each on a US Letter page you can print at home, with the answer on its own page. '
                'Every grid, clue and answer comes from the book itself and was checked by a solver program.</p>'
                + "".join(groups)
                + self.packs_section(root1)
                + '<h2>How to print</h2><p>Open a puzzle, then use its <strong>Print the puzzle</strong> button to get the PDF. '
                  'Print at 100% (actual size) on US Letter paper. The answer is on the last page of each PDF and on the puzzle\'s answer page.</p>'
                + f'<h2>Printing for a group?</h2><p>Activity directors, caregivers and group leaders: see <a href="{root1}activity-directors/">Large-print puzzles for activity directors</a> '
                  'for a 15-minute puzzle hour plan, the Group license on our printable packs and step-by-step tips for printing a set of puzzles for a group.</p>')
        hub_desc = ("Large print printable puzzles for seniors and adults, with answers: bird word searches, daily and hard sudoku, "
                    "mystery logic grid puzzles, a cryptogram and a kids' science experiment.")
        coll = {"@type": "CollectionPage", "name": "Large Print Printable Puzzles for Seniors and Adults", "description": hub_desc,
                "url": page_url(self.base, "printables/"),
                "hasPart": [{"@id": page_url(self.base, self.printable_path(x["slug"])) + "#printable"} for x in self.printables]}
        self.write("printables/", body, "Large Print Printable Puzzles for Seniors (with Answers)", hub_desc,
                   1, [self.org(), self.crumbs_ld(crumbs), coll], current="printables/")
        for x in self.printables:
            self.build_printable(x)

    def build_printable(self, x):
        path = self.printable_path(x["slug"])
        apath = self.printable_path(x["slug"], answers=True)
        url = page_url(self.base, path)
        root = self.rel(2)
        crumbs = [("Home", ""), ("Printables", "printables/"), (x["title"], path)]
        book = self.by_slug[x["book"]["slug"]]
        pdf_href = f'{root}printables/{esc(x["pdf"])}'
        intro = "".join(('<p class="lede">%s</p>' if i == 0 else "<p>%s</p>") % esc(t) for i, t in enumerate(x["intro"]))
        siblings = [y for y in self.printables if y["category"] == x["category"] and y["slug"] != x["slug"]]
        more = "".join(f'<li><a href="{root}{self.printable_path(y["slug"])}">{esc(y["title"])}</a></li>' for y in siblings)
        # one page of each other adult puzzle kind, so every puzzle page links across kinds (kids' pages stay separate)
        if x["category"] != "kids":
            for cat, _ in PRINTABLE_GROUPS:
                other = next((y for y in self.printables if y["category"] == cat), None)
                if cat not in ("kids", x["category"]) and other:
                    more += f'<li><a href="{root}{self.printable_path(other["slug"])}">{esc(other["title"])}</a></li>'
        more += f'<li><a href="{root}printables/">All printables</a></li>'
        if self.data.get("printable_packs"):
            more += f'<li><a href="{root}printables/#packs">Printable puzzle packs: 90 puzzles, 60 winter and holiday puzzles, or a 6-puzzle sample</a></li>'
        body = (self.crumbs_html(crumbs, root) + '<article class="printable">'
                f'<p class="kicker">{esc(x["kicker"])}</p><h1>{esc(x["h1"])}</h1>{intro}'
                f'<p class="actions"><a class="btn" href="{pdf_href}">Print the puzzle (PDF, {x["pdf_pages"]} pages, {x["pdf_kb"]} KB)</a>'
                f'<a class="btn alt" href="answers/">See the answer</a></p>'
                + self.images_html(x["images"], root)
                + '<p class="note">To print: open the PDF and print at 100% (actual size) on US Letter paper. The answer is on the last page.</p>'
                + self.from_book_html(x, root)
                + self.details_html(x["details"])
                + f'<h2>More printables</h2><ul class="more">{more}</ul>'
                + ('' if x["category"] == "kids" else
                   f'<p>Running puzzle time for a group? See <a href="{root}activity-directors/">Large-print puzzles for activity directors</a> '
                   'for printing tips and a 15-minute session plan.</p>')
                + '</article>')
        work = {"@type": "CreativeWork", "@id": url + "#printable", "name": x["title"], "description": x["description"], "url": url,
                "image": self.base + "/printables/" + x["images"][0]["src"], "inLanguage": "en",
                "publisher": {"@id": self.base + "/#organization"},
                "isBasedOn": {"@id": page_url(self.base, self.product_path(book["slug"])) + "#book"},
                "associatedMedia": {"@type": "MediaObject", "contentUrl": self.base + "/printables/" + x["pdf"], "encodingFormat": "application/pdf"}}
        self.write(path, body, x.get("seo_title") or f'{x["title"]} | Printable | Bright Orbit', x["description"], 2,
                   [self.org(), self.crumbs_ld(crumbs), work], og_image=self.base + "/printables/" + x["images"][0]["src"],
                   og_image_alt=x["images"][0]["alt"], current="printables/")
        # answer page (kept out of search results so it doesn't compete with the puzzle page)
        a = x["answer"]
        aroot = self.rel(3)
        acrumbs = crumbs + [("Answer", apath)]
        lead = f'<p class="lede"><strong>{esc(a["lead"])}</strong></p>' if a.get("lead") else ""
        table = ""
        if a.get("table"):
            t = a["table"]
            head = "".join(f'<th scope="col">{esc(h)}</th>' for h in t["head"])
            rows = "".join('<tr{}>{}</tr>'.format(' class="hot"' if r[0] in t["hot"] else "", "".join(f"<td>{esc(c)}</td>" for c in r)) for r in t["rows"])
            table = f'<table class="answer-grid"><caption>Full solution</caption><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'
        abody = (self.crumbs_html(acrumbs, aroot) + '<article class="printable">'
                 f'<p class="kicker">Answer</p><h1>{esc(a["h1"])}</h1>{lead}{table}'
                 + self.images_html(a["images"], aroot)
                 + self.details_html(a["details"])
                 + f'<p class="actions"><a class="btn alt" href="../">Back to the puzzle</a><a class="btn" href="{aroot}printables/{esc(x["pdf"])}">Print the puzzle (PDF)</a></p>'
                 + self.from_book_html(x, aroot) + '</article>')
        self.write(apath, abody, f'Answer: {x["title"]} | Bright Orbit', a["description"], 3,
                   [self.org(), self.crumbs_ld(acrumbs)], og_image=self.base + "/printables/" + a["images"][0]["src"],
                   og_image_alt=a["images"][0]["alt"], current="printables/", noindex=True)

    AD_TITLE = "Large-Print Puzzles for Activity Directors and Group Leaders"
    AD_DESC = ("Large-print puzzles for activity directors and group leaders: a 15-minute puzzle hour plan, "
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
        self.write("about/", self.crumbs_html(crumbs, root) + content, "About Bright Orbit | How our products are made",
                   "Bright Orbit is a small independent publisher. Our puzzle books, kids' book and skill pack are made with AI assistance; here is how, and what we check.",
                   1, [self.org(), self.crumbs_ld(crumbs), about], current="about/")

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
             "Imprints: Bright Orbit Puzzles (puzzle books), Bright Orbit Books (children's books) and Bright Orbit (umbrella brand; publisher of the Gumroad skill pack).",
             "All products are made with AI assistance. Puzzles are generated by seeded software and checked by separate solver programs.",
             "Status words used on this site: 'Submitted to Amazon, in review' and 'Launching soon' mean the book is not yet on sale; 'Coming soon' means it is still being prepared. No product has customer reviews or ratings yet.",
             f"Last updated: {self.today}.", "", "## Products", ""]
        L += [self.product_line(p) for p in self.products]
        if self.printables:
            L += ["", "## Printables", "",
                  f"Real puzzles from the books as printable US Letter pages, each with an answer page and a PDF. Index: {page_url(self.base, 'printables/')}", ""]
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
              f"- [About Bright Orbit]({page_url(self.base, 'about/')}): who we are, how products are made with AI assistance, and what we do not claim.",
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
        for p in self.products:
            self.build_product(p)
            for old in p.get("former_slugs", []):
                self.build_redirect(old, p)
        self.build_printables()
        self.build_guides()
        self.build_activity_directors()
        self.build_about()
        self.build_404()
        self.build_sitemap()
        self.build_robots()
        self.build_llms()
        self.build_indexnow_key()
        print(f"Built {len(self.pages)} indexable pages + 404 into {self.out}")
        print(f"Base URL: {self.base}")
        if "REPLACE-ME" in self.base:
            print("WARNING: base_url is still the placeholder. Run: py build.py --base-url https://<final-domain>")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", help="final site address, e.g. https://name.github.io (saved to products.json)")
    ap.add_argument("--set", nargs="+", action="append", default=[], metavar=("SLUG", "KEY=VALUE"),
                    help="set fields on a product (or 'site') and save, e.g. --set <slug> asin=B0... amazon_url=https://...")
    ap.add_argument("--out", default=OUT_DEFAULT)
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
    if changed:
        save(data)
    Site(data, args.out, args.date).build()


if __name__ == "__main__":
    main()
