"""Separate check of the theme word searches: every test in tools/holiday/verify_holiday.py, plus that no word is in
Pack 1's own word search on the same theme.  py site/tools/themes/verify_themes.py"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "holiday"))
import verify_holiday as V      # noqa: E402

V.DATA = V.SITE / "data" / "printables-themes.json"
V.PACK_THEMES = V.assigned(V.ROOT / "products" / "12-printable-puzzle-pack" / "src" / "content.py", "WORD_SEARCH")
made = {p["title"] for p in json.loads((V.ROOT / "products" / "12-printable-puzzle-pack" / "puzzles.json").read_text(
    encoding="utf-8"))["puzzles"] if p["kind"] == "wordsearch"}
for x in json.loads(V.DATA.read_text(encoding="utf-8"))["printables"]:
    theme = x["pack"]["theme"]
    same = {V.letters(w) for w in dict(V.PACK_THEMES)[theme]} & {V.letters(w) for w in x["details"][0]["ul"]}
    if theme not in made or same:
        sys.exit("FAIL %s: pack theme %r, shared words %s" % (x["slug"], theme, sorted(same)))
print("No word shared with Pack 1's own puzzle on the theme")
V.main()
