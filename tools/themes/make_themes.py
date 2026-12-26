"""Make the everyday-theme word searches (matched to the themes of the most-watched Shorts) that point to Pack 1.

  py site/tools/themes/make_themes.py           (needs no window; draws with headless Edge, one page at a time)
  py site/tools/themes/make_themes.py --all     (draw every theme again; without it, themes already in the data are kept)

Same sheet, grid maker and safety rules as tools/holiday/make_holiday.py, which is imported. Writes
site/data/printables-themes.json and the PNG and PDF files in site/static/printables/.
Each word list is new: none of its words is in Pack 1's word search on the same theme, so nobody who buys the pack
gets the same puzzle twice. Check with: py site/tools/themes/verify_themes.py
"""
import json
import os
import random
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "holiday"))
import make_holiday as H        # noqa: E402

DATA = os.path.join(H.SITE, "data", "printables-themes.json")
SEED = 20261225
H.PACK_SLUG = "large-print-printable-puzzles-1"
PACK_URL = "brightorbitpuzzles.gumroad.com/l/" + H.PACK_SLUG

# pack_theme = the title of Pack 1's own word search on the theme; campaign = the tag on the page's one shop link
THEMES = [
    dict(slug="game-night-large-print-word-search", theme="Game Night", title="Game Night Large Print Word Search",
         seo_title="Game Night Word Search Printable, Large Print (with Answers)",
         pack_theme="Game Night", campaign="ws-game-night",
         words=["BACKGAMMON", "BRIDGE", "CANASTA", "CHARADES", "CRIBBAGE", "EUCHRE", "HEARTS", "MAHJONG", "PINOCHLE",
                "SHUFFLE", "SPADES", "TRIVIA"],
         about="Bridge, cribbage, canasta and charades: twelve game night words in big, bold letters. Put a copy at each "
               "place while everyone arrives, or keep it for a quiet evening between card nights."),
    dict(slug="soup-large-print-word-search", theme="Soup", title="Soup Large Print Word Search",
         seo_title="Soup Word Search Printable, Large Print (with Answers)",
         pack_theme="The Soup Pot", campaign="ws-soup",
         words=["BAY LEAF", "BISQUE", "CHICKEN", "CROUTONS", "DUMPLINGS", "GARLIC", "MUSHROOM", "PARSLEY", "POTATO",
                "SIMMER", "SPLIT PEA", "THYME"],
         about="Dumplings, split pea, a bay leaf and a handful of croutons: twelve soup words in big, bold letters, about "
               "right for the time a pot takes to simmer."),
    dict(slug="rainy-day-large-print-word-search", theme="Rainy Day", title="Rainy Day Large Print Word Search",
         seo_title="Rainy Day Word Search Printable, Large Print (with Answers)",
         pack_theme="Rainy Day", campaign="ws-rainy-day",
         words=["BLANKET", "COCOA", "DOWNPOUR", "DRIZZLE", "FORECAST", "JIGSAW", "LIGHTNING", "MATINEE", "PONCHO",
                "SHOWER", "THUNDER", "WINDOWPANE"],
         about="A downpour on the windowpane, a blanket and a cup of cocoa: twelve rainy day words in big, bold letters "
               "for an afternoon indoors."),
    dict(slug="knitting-large-print-word-search", theme="Knitting", title="Knitting Large Print Word Search",
         seo_title="Knitting Word Search Printable, Large Print (with Answers)",
         pack_theme="Knitting Basket", campaign="ws-knitting",
         words=["AFGHAN", "ALPACA", "BIND OFF", "BOOTIES", "CASHMERE", "CAST ON", "MERINO", "MOHAIR",
                "RIBBING", "SHAWL", "SLEEVES", "SWEATER"],
         about="Cast on, bind off, and plenty of merino in between: twelve knitting words in big, bold letters, for a "
               "knitting circle or a rest between rows."),
    dict(slug="tea-large-print-word-search", theme="Tea", title="Tea Large Print Word Search",
         seo_title="Tea Word Search Printable, Large Print (with Answers)",
         pack_theme="Hot Drinks", campaign="ws-tea", seed=2026122601,
         words=["BISCUIT", "DARJEELING", "EARL GREY", "GINGER", "INFUSER", "JASMINE", "KETTLE", "LEMON", "OOLONG", "SCONES",
                "STRAINER", "TEAPOT"],
         about="Earl Grey, oolong, a warm teapot and a plate of scones: twelve tea words in big, bold letters. Put the "
               "kettle on and see how many you find before it boils."),
    dict(slug="country-fair-large-print-word-search", theme="Country Fair", title="Country Fair Large Print Word Search",
         seo_title="Country Fair Word Search Printable, Large Print (with Answers)",
         pack_theme="Country Fair", campaign="ws-country-fair", seed=2026122602,
         words=["APPLE PIE", "AUCTION", "FIDDLE", "FUNNEL CAKE", "HAYRIDE", "JUDGES", "LIVESTOCK", "MIDWAY", "RODEO",
                "ROOSTER", "TICKETS", "TROPHY"],
         about="Funnel cake on the midway, a hayride and a slice of apple pie: twelve country fair words in big, "
               "bold letters."),
]


def main():
    for t in THEMES:
        for w in map(H.GEN.key, t["words"]):
            bad = [b for b in H.PACK_CONTENT.BLOCKED if b in w or b in w[::-1]]
            assert not bad, (t["theme"], w, bad)
    kept = {}
    if "--all" not in sys.argv and os.path.exists(DATA):
        with open(DATA, encoding="utf-8") as f:
            kept = {x["slug"]: x for x in json.load(f)["printables"]}
    rng, items = random.Random(SEED), []        # the first four share one sequence; later themes carry their own seed
    work = tempfile.mkdtemp(prefix="bo-themes-")
    try:
        for t in THEMES:
            if t["slug"] in kept:
                items.append(kept[t["slug"]])
                continue
            H.MORE = ('90 more large print puzzles to print, Pack 1:<br><a href="https://%s?utm_source=printable&amp;utm_medium=pdf'
                      '&amp;utm_campaign=%s">%s</a>' % (PACK_URL, t["campaign"], PACK_URL))
            x = H.build_wordsearch(work, t, random.Random(t["seed"]) if "seed" in t else rng)
            x["pack"].update(theme=t["pack_theme"], campaign=t["campaign"])
            items.append(x)
            print("%s: %d KB pdf" % (x["slug"], x["pdf_kb"]), flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"printables": items}, f, indent=1, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
