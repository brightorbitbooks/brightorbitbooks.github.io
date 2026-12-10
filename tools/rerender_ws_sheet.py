"""Re-render a word-search printable (page PNG, thumbnail, PDF) so its direction line matches the site text.

  py site/tools/rerender_ws_sheet.py <slug> [<slug> ...]

The sheets are drawn by Content Studio's generator (marketing/content/batch-02/_src/printables.py), which prints
the book's level description ("All eight directions, mixed evenly.") under the title. That line describes a
whole level, not one puzzle, so it can be wrong for a single grid. This tool imports that generator read only,
swaps the line for the one in data/printables.json (intro: "Level: X. <direction line> Print it, ..."), and
renders into static/printables/. The grid, words and layout are the generator's own. The answer-page PNG is
kept as it was (its content does not change); the PDF holds both pages. pdf_kb in printables.json is updated.

Check afterwards with: py site/tools/check_ws_directions.py
"""
import json
import os
import re
import shutil
import sys
import tempfile

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SITE)
GEN = os.path.join(ROOT, "marketing", "content", "batch-02", "_src")
DATA = os.path.join(SITE, "data", "printables.json")


def direction_line(x):
    m = re.match(r"Level: [^.]+\. (.+?) Print it,", x["intro"][1])
    if not m:
        raise SystemExit("%s: cannot find the direction line in intro[1]" % x["slug"])
    return m.group(1)


def main(slugs):
    os.environ.setdefault("BO_WORK", tempfile.mkdtemp(prefix="bo-ws-rerender-"))
    sys.path.insert(0, GEN)
    import common as C        # noqa: E402  (read only: marketing/ belongs to Content Studio)
    import printables as PR   # noqa: E402

    with open(DATA, encoding="utf-8") as f:
        doc = json.load(f)
    items = {x["slug"]: x for x in doc["printables"]}
    real_ws = C.wordsearch
    for slug in slugs:
        x = items[slug]
        assert x["category"] == "wordsearch", slug
        line = direction_line(x)
        num = x["data"]["puzzle"]

        def patched(n, line=line):
            pz = real_ws(n)          # the book's own puzzle, cross-checked against interior.html
            pz["level_desc"] = line
            return pz
        C.wordsearch = patched
        ans = os.path.join(PR.OUT, x["answer"]["images"][0]["src"])
        keep = ans + ".keep"
        shutil.copyfile(ans, keep)
        try:
            out = PR.build_wordsearch(num, slug, x["intro"][0].split(" This is puzzle")[0])
        finally:
            shutil.move(keep, ans)
            C.wordsearch = real_ws
        # what the generator would print must equal what the page says
        assert out["intro"][1] == x["intro"][1], (out["intro"][1], x["intro"][1])
        assert out["data"]["grid"] == x["data"]["grid"], slug
        assert out["images"][0]["src"] == x["images"][0]["src"] and out["pdf"] == x["pdf"], slug
        x["pdf_kb"] = out["pdf_kb"]
        print("rendered %s: '%s' (pdf %d KB)" % (slug, line, out["pdf_kb"]))
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
