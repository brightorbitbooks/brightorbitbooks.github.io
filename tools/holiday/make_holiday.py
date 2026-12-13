"""Make the holiday printables that do not come from a book (their "source" is the Winter & Holiday pack).

  py site/tools/holiday/make_holiday.py

Writes site/data/printables-holiday.json (same shape as printables.json, with "pack" instead of "book") and, for each
puzzle, <slug>-p1.png, <slug>-answers.png, <slug>-thumb.png and <slug>.pdf in site/static/printables/.
It is a separate file on purpose: Content Studio's generator rewrites printables.json from the books.

The grids and the letter code come from the Winter pack's own generator (products/22, imported read only); the word
lists and the saying are written here and are not in that pack. Every sheet's text is 24 px (18 point) or larger.
Check the result with: py site/tools/holiday/verify_holiday.py
"""
import base64
import html
import json
import math
import os
import random
import shutil
import string
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True          # importing products/22 must not write into its folder

SITE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(SITE)
sys.path.insert(0, os.path.join(ROOT, "products", "22-winter-printable-pack", "src"))
import content as PACK_CONTENT          # noqa: E402
import generate as GEN                  # noqa: E402

OUT = os.path.join(SITE, "static", "printables")
DATA = os.path.join(SITE, "data", "printables-holiday.json")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SEED = 20261212
PACK_SLUG = "winter-large-print-puzzles"
PACK_URL = "brightorbitpuzzles.gumroad.com/l/" + PACK_SLUG
N = 13
NAVY, TEAL, BLUE = "#0B2545", "#0d6b63", "#1f6fd1"
E = html.escape

WORD_SEARCHES = [
    dict(slug="christmas-large-print-word-search", theme="Christmas", title="Christmas Large Print Word Search",
         seo_title="Christmas Large Print Word Search Printable (with Answers)",
         words=["ANGEL", "CANDY CANE", "CAROLERS", "CHIMNEY", "FIREPLACE", "MANGER", "NUTCRACKER", "PRESENTS",
                "REINDEER", "SLEIGH", "SNOWMAN", "STOCKING"],
         about="Reindeer, stockings, carolers and candy canes: twelve Christmas words in big, bold letters, for a quiet "
               "half hour in December or a table of puzzlers after Christmas dinner."),
    dict(slug="new-years-large-print-word-search", theme="New Year\u2019s", title="New Year\u2019s Large Print Word Search",
         seo_title="New Year\u2019s Large Print Word Search Printable (with Answers)",
         words=["BALLOONS", "CALENDAR", "CELEBRATE", "CONFETTI", "COUNTDOWN", "FIREWORKS", "JANUARY", "MIDNIGHT",
                "NOISEMAKER", "RESOLUTION", "STREAMERS", "TOAST"],
         about="Confetti, noisemakers and the countdown to midnight: twelve New Year words for New Year\u2019s Eve, "
               "New Year\u2019s Day or the first puzzle hour of January."),
]
SAYING = "CHRISTMAS COMES BUT ONCE A YEAR."     # a traditional English proverb
HINT_LETTERS = ["E", "S"]

# ---------------------------------------------------------------- drawing
with open(r"C:\Windows\Fonts\Roboto-Regular.ttf", "rb") as fh:
    FONT = base64.b64encode(fh.read()).decode("ascii")
with open(os.path.join(SITE, "static", "images", "logo.png"), "rb") as fh:
    LOGO = "data:image/png;base64," + base64.b64encode(fh.read()).decode("ascii")

CSS = """@font-face{font-family:'BO Roboto';src:url(data:font/ttf;base64,%(font)s) format('truetype');}
@page{size:8.5in 11in;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html,body{font-family:'BO Roboto';color:#111;background:#fff}
.pg{width:816px;height:1056px;position:relative;overflow:hidden;padding:36px 52px 0;break-after:page;page-break-after:always}
.pg:last-child{break-after:auto;page-break-after:auto}
.hdr{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid %(navy)s;padding-bottom:8px}
.hdr .bm{display:flex;align-items:center;gap:10px;font-size:24px;font-weight:700;color:%(navy)s}
.hdr img{width:34px;height:34px;border-radius:7px}
.hdr .u{font-size:24px;color:#333}
.kick{font-size:24px;letter-spacing:1px;font-weight:700;color:%(teal)s;margin-top:14px;text-transform:uppercase}
h1{font-size:42px;line-height:1.08;color:%(navy)s;margin-top:2px}
.sub{font-size:24px;color:#333;margin-top:6px;line-height:1.28}
.ftr{position:absolute;left:52px;right:52px;bottom:26px;border-top:2px solid #bbb;padding-top:8px;font-size:24px;color:#333;line-height:1.28}
.ftr a{color:%(navy)s;font-weight:700;text-decoration:none}
.c{text-align:center}
.wl{display:grid;grid-template-columns:1fr 1fr 1fr;column-gap:14px;row-gap:3px;margin-top:12px}
.wl div{font-size:25px;font-weight:700;display:flex;align-items:center;gap:10px;white-space:nowrap}
.wl span{display:inline-block;width:20px;height:20px;border:2.5px solid #000;border-radius:3px;flex:none}
.lbl{font-size:24px;font-weight:700;color:%(navy)s;margin-top:20px;text-align:center}
""" % dict(font=FONT, navy=NAVY, teal=TEAL)

HDR = ('<div class="hdr"><div class="bm"><img src="%s" alt="">Bright Orbit Puzzles</div>'
       '<div class="u">brightorbitbooks.github.io</div></div>') % LOGO
MORE = ('More winter and holiday puzzles: our 60-puzzle pack at<br><a href="https://%s">%s</a>' % (PACK_URL, PACK_URL))


def doc(pages):
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>'
            % (CSS, "".join('<div class="pg">%s</div>' % p for p in pages)))


def footer(text):
    return '<div class="ftr">%s</div>' % text


def ws_svg(grid, cell, fs, places=None):
    n = len(grid)
    pad = 6
    w = n * cell + 2 * pad
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (w, w, w, w),
         '<rect x="2" y="2" width="%d" height="%d" rx="14" fill="#fff" stroke="#000" stroke-width="3"/>' % (w - 4, w - 4)]
    used = set()
    for p in places or []:
        dr, dc = GEN.DIRS[p["dir"]]
        length = len(GEN.key(p["word"]))
        r0, c0 = p["row"] - 1, p["col"] - 1
        x1, y1 = pad + (c0 + .5) * cell, pad + (r0 + .5) * cell
        x2, y2 = pad + (c0 + dc * (length - 1) + .5) * cell, pad + (r0 + dr * (length - 1) + .5) * cell
        ln, ang = math.hypot(x2 - x1, y2 - y1), math.degrees(math.atan2(y2 - y1, x2 - x1))
        h = cell * .78
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="#FFD43B" fill-opacity=".45" '
                 'stroke="#000" stroke-width="2" transform="rotate(%.2f %.1f %.1f)"/>'
                 % (x1 - h / 2, y1 - h / 2, ln + h, h, h / 2, ang, x1, y1))
        used.update((r0 + dr * i, c0 + dc * i) for i in range(length))
    for r in range(n):
        for c in range(n):
            dim = places is not None and (r, c) not in used
            o.append('<text x="%.1f" y="%.1f" font-family="BO Roboto" font-size="%d" font-weight="%s" fill="%s" '
                     'text-anchor="middle" dominant-baseline="central">%s</text>'
                     % (pad + (c + .5) * cell, pad + (r + .5) * cell + 1, fs, "400" if dim else "700",
                        "#8a8a8a" if dim else "#000", grid[r][c]))
    o.append("</svg>")
    return "".join(o)


def crypt_html(cipher, key, shown, cell=52):
    """Code letters with a writing line above each; `shown` = plain letters already filled in."""
    inv = {v: k for k, v in key.items()}
    lines, cur = [], []
    for word in cipher.split(" "):
        if cur and len(cur) + 1 + len(word) > 12:
            lines.append(cur)
            cur = []
        if cur:
            cur.append(" ")
        cur += list(word)
    lines.append(cur)
    out = []
    for line in lines:
        cells = []
        for ch in line:
            if ch == " ":
                cells.append('<div style="width:%dpx"></div>' % (cell // 2))
            elif not ch.isalpha():
                cells.append('<div style="width:%dpx;font-size:40px;font-weight:700;align-self:flex-start;padding-top:14px">%s</div>'
                             % (cell // 2, E(ch)))
            else:
                a = inv[ch] if inv[ch] in shown else ""
                cells.append('<div style="width:%dpx;text-align:center"><div style="height:58px;border-bottom:3px solid #000;'
                             'margin:0 5px;font-size:42px;line-height:58px;font-weight:700;color:%s">%s</div>'
                             '<div style="font-size:34px;font-weight:700;margin-top:4px;color:#444">%s</div></div>'
                             % (cell, BLUE, a, ch))
        out.append('<div style="display:flex;justify-content:center;margin-top:18px">%s</div>' % "".join(cells))
    return "".join(out)


def key_table(key, shown):
    inv = {v: k for k, v in key.items()}
    a = string.ascii_uppercase
    td = 'style="border:2px solid #777;width:50px;height:44px;text-align:center;font-size:26px;%s"'
    rows = ""
    for h in (0, 13):
        rows += "<tr>%s</tr>" % "".join("<td %s>%s</td>" % (td % "font-weight:700;background:#eef1f6", ch) for ch in a[h:h + 13])
        rows += "<tr>%s</tr>" % "".join("<td %s>%s</td>" % (td % ("font-weight:700;color:%s" % BLUE), inv.get(ch) if inv.get(ch) in shown else "")
                                        for ch in a[h:h + 13])
    return '<table style="border-collapse:collapse;margin:8px auto 0">%s</table>' % rows


# ---------------------------------------------------------------- rendering (headless Edge, local files only)
def edge(work, args, html_text):
    hp = os.path.join(work, "page.html")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html_text)
    prof = tempfile.mkdtemp(prefix="p-", dir=work)
    base = [EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--disable-extensions",
            "--user-data-dir=" + prof]
    subprocess.run(base + args + ["file:///" + hp.replace("\\", "/")], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=180)
    shutil.rmtree(prof, ignore_errors=True)


def render(work, target, html_text, scale=None):
    """PNG (scale = device scale factor) or PDF (scale None) written to `target`."""
    tmp = os.path.join(work, "out.png" if scale else "out.pdf")
    for _ in range(3):              # headless Edge now and then exits without writing
        if os.path.exists(tmp):
            os.remove(tmp)
        edge(work, ["--force-device-scale-factor=%s" % scale, "--screenshot=" + tmp, "--window-size=816,1056"] if scale
             else ["--no-pdf-header-footer", "--print-to-pdf=" + tmp], html_text)
        if os.path.exists(tmp):
            shutil.move(tmp, target)
            return
    raise RuntimeError("Edge did not write " + target)


def render_all(work, slug, page, answer):
    render(work, os.path.join(OUT, slug + "-p1.png"), doc([page]), 150 / 96)
    render(work, os.path.join(OUT, slug + "-answers.png"), doc([answer]), 150 / 96)
    render(work, os.path.join(OUT, slug + "-thumb.png"), doc([page]), 0.5)
    pdf = os.path.join(OUT, slug + ".pdf")
    render(work, pdf, doc([page, answer]))
    return dict(thumb=slug + "-thumb.png", pdf=slug + ".pdf", pdf_pages=2,
                pdf_kb=max(1, round(os.path.getsize(pdf) / 1024)))


def image(src, alt):
    return dict(src=src, w=1275, h=1650, alt=alt)


# ---------------------------------------------------------------- puzzles
DIR_WORDS = {"E": "across, left to right", "S": "down", "SE": "diagonally down to the right"}
DIRECTIONS = "Words read forward: across, down, and a few diagonals. Never backwards."


def build_wordsearch(work, spec, rng):
    words = sorted(spec["words"], key=GEN.key)
    keys = [GEN.key(w) for w in words]
    while True:         # easy puzzle: all three forward directions, and only two or three diagonals
        grid, places = GEN.place_words(rng, keys, {"E": 5, "S": 5, "SE": 1}, N, "".join(keys), True)
        if 2 <= sum(p["dir"] == "SE" for p in places) <= 3 and len({p["dir"] for p in places}) == 3:
            break
    places = [dict(word=w, row=p["row"] + 1, col=p["col"] + 1, dir=p["dir"]) for w, p in zip(words, places)]
    theme, slug = spec["theme"], spec["slug"]
    rows = math.ceil(len(words) / 3)
    ordered = [words[c * rows + r] if c * rows + r < len(words) else "" for r in range(rows) for c in range(3)]
    wl = "".join("<div>%s</div>" % (("<span></span>" + E(w)) if w else "") for w in ordered)
    page = (HDR + '<div class="kick">Large print word search &middot; Easy</div><h1>%s Word Search</h1>'
            '<div class="sub">Find each word in the grid. %s</div>'
            '<div class="c" style="margin-top:12px">%s</div><div class="wl">%s</div>%s') % (
        E(theme), DIRECTIONS, ws_svg(grid, 41, 29), wl, footer(MORE))
    answer = (HDR + '<div class="kick">Answer key</div><h1>%s Word Search</h1>'
              '<div class="sub">Every word is circled.</div><div class="c" style="margin-top:20px">%s</div>%s') % (
        E(theme), ws_svg(grid, 50, 30, places), footer(MORE))
    files = render_all(work, slug, page, answer)
    placed = ["%s: starts in row %d, column %d, and reads %s." % (p["word"], p["row"], p["col"], DIR_WORDS[p["dir"]])
              for p in places]
    title = spec["title"]
    return dict(
        slug=slug, category="wordsearch",
        pack=dict(slug=PACK_SLUG),
        title=title, h1="%s (Printable, with Answers)" % title, seo_title=spec["seo_title"],
        kicker="Printable \u00b7 large print word search",
        description="%s to print or play on screen: %d words in a %d x %d grid with big letters, Easy level, with an "
                    "answer key." % (title, len(words), N, N),
        intro=[spec["about"], "Level: Easy. %s Print it, grab a pencil, and check your work on the answer page." % DIRECTIONS],
        images=[image(slug + "-p1.png", "Printable %s large print word search: a %d by %d grid of large bold letters with the %d "
                                        "words to find listed below in three columns." % (theme, N, N, len(words)))],
        details=[dict(h="Words to find", ul=words)],
        answer=dict(
            h1="Answer key: %s" % title,
            description="Answer key for the %s, with every word circled and its position listed." % title,
            images=[image(slug + "-answers.png", "Answer key for the %s word search: the same %d by %d grid with all %d words "
                                                 "circled in yellow." % (theme, N, N, len(words)))],
            details=[dict(h="Where each word is", ul=placed)]),
        data=dict(grid=grid, places=places),
        **files)


def build_cryptogram(work, rng):
    slug, title = "christmas-cryptogram-large-print", "Christmas Cryptogram: Decode the Saying"
    letters = list(string.ascii_uppercase)
    while True:
        perm = letters[:]
        rng.shuffle(perm)
        if any(a == b for a, b in zip(letters, perm)):
            continue
        key = dict(zip(letters, perm))          # real letter -> code letter
        cipher = "".join(key.get(ch, ch) for ch in SAYING)
        run = "".join(ch for ch in cipher if ch.isalpha() or ch == " ").split()
        if not any(b in w or b in w[::-1] for w in run for b in PACK_CONTENT.BLOCKED):
            break
    used = sorted({ch for ch in SAYING if ch.isalpha()})
    hints = [dict(cipher=key[p], plain=p) for p in HINT_LETTERS]
    hint_html = " and ".join("<b>%s</b> = <b>%s</b>" % (h["cipher"], h["plain"]) for h in hints)
    page = (HDR + '<div class="kick">Large print cryptogram</div><h1>Christmas Cryptogram</h1>'
            '<div class="sub">This traditional Christmas saying is in code: each letter stands for a different letter. '
            'Write the real letters on the lines.</div>'
            '<div style="font-size:26px;margin-top:10px">Hints: %s (filled in for you)</div>%s'
            '<div class="lbl">Code letters on top, your real letters below</div>%s%s') % (
        hint_html, crypt_html(cipher, key, set(HINT_LETTERS)), key_table(key, set(HINT_LETTERS)), footer(MORE))
    answer = (HDR + '<div class="kick">Answer</div><h1>Christmas Cryptogram</h1>'
              '<div style="font-size:30px;font-weight:700;margin-top:14px;color:%s">%s</div>%s'
              '<div class="lbl" style="margin-top:34px">The key for every letter in the saying</div>%s%s') % (
        NAVY, E(SAYING), crypt_html(cipher, key, set(used)), key_table(key, set(used)), footer(MORE))
    files = render_all(work, slug, page, answer)
    hint_text = " and ".join("%s = %s" % (h["cipher"], h["plain"]) for h in hints)
    return dict(
        slug=slug, category="cryptogram",
        pack=dict(slug=PACK_SLUG),
        title=title, h1="Christmas Cryptogram Printable for Adults: Decode the Saying (with Answers)",
        seo_title="Christmas Cryptogram Printable in Large Print (with Answers)",
        kicker="Printable \u00b7 large print cryptogram",
        description="A large print Christmas cryptogram for adults: decode a traditional saying. Two hint letters, a letter "
                    "key to fill in, and the answer on page 2.",
        intro=["A short code puzzle for the Christmas table or a December afternoon. A traditional saying you have "
               "very likely heard is written in a letter-swap code: each letter stands for a different letter, the "
               "same all the way through.",
               "Two hint letters are filled in for you. Start with them, then look for short words and repeated letters."],
        images=[image(slug + "-p1.png", "Printable Christmas cryptogram: code words in large bold letters with a line above "
                                        "each letter, the hints %s filled in, and an A to Z letter key below." % hint_text)],
        details=[dict(h="How to solve it", ul=["Each code letter always stands for the same real letter, and no letter stands for itself.",
                                               "Fill in the hints everywhere they appear first.",
                                               "A word of one letter is usually A or I.",
                                               "Use the key table so you never use a real letter twice."]),
                 dict(h="The code", p=[cipher])],
        answer=dict(
            h1="Answer: Christmas Cryptogram",
            description="The answer to the large print Christmas cryptogram, with the decoded saying and the letter key.",
            images=[image(slug + "-answers.png", "Answer page for the Christmas cryptogram: the decoded saying written in above "
                                                 "the code letters, and the filled-in letter key.")],
            lead=SAYING,
            details=[dict(h="The letter key (code = real)", ul=["%s = %s" % (key[p], p) for p in used])]),
        data=dict(cipher=cipher, plain=SAYING, hints=hints),
        **files)


def main():
    rng = random.Random(SEED)
    work = tempfile.mkdtemp(prefix="bo-holiday-")
    try:
        items = [build_wordsearch(work, spec, rng) for spec in WORD_SEARCHES]
        items.append(build_cryptogram(work, rng))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"printables": items}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for x in items:
        print("%s: %d KB pdf" % (x["slug"], x["pdf_kb"]))


if __name__ == "__main__":
    main()
