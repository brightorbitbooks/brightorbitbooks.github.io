"""Render the FRONT panel of each product cover to a web PNG (stdlib + headless Edge).

Run once (or after a cover changes):  py render_covers.py
Output: static/images/<slug>.png, plus static/images/logo.png and og-default.png.

Covers are full KDP wraps (back + spine + front). The front panel is the right-hand
(trim width + 0.125 in bleed) of the wrap, so we show the wrap inside a clipped,
scaled iframe and screenshot just that window.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT = os.path.join(HERE, "static", "images")
TARGET_W = 600  # px width of the rendered front cover


def file_url(path):
    return "file:///" + path.replace("\\", "/")


def shoot(html, out_png, w, h):
    tmp = tempfile.mkdtemp(prefix="bo-cover-")
    page = os.path.join(tmp, "wrap.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write(html)
    profile = os.path.join(tmp, "profile")
    cmd = [EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--force-device-scale-factor=1", f"--user-data-dir={profile}",
           "--virtual-time-budget=3000", f"--screenshot={out_png}",
           f"--window-size={w},{h}", file_url(page)]
    subprocess.run(cmd, check=False, capture_output=True, timeout=120)
    for _ in range(20):
        if os.path.exists(out_png) and os.path.getsize(out_png) > 0:
            return True
        time.sleep(0.5)
    return False


def render_cover(slug, cover_html, trim_w_in):
    with open(cover_html, encoding="utf-8") as f:
        src = f.read()
    m = re.search(r"@page\s*\{\s*size:\s*([\d.]+)in\s+([\d.]+)in", src)
    wrap_w, wrap_h = float(m.group(1)), float(m.group(2))
    front_w = trim_w_in + 0.125
    scale = TARGET_W / (front_w * 96)
    win_w = TARGET_W
    win_h = round(wrap_h * 96 * scale)
    left = -(wrap_w - front_w) * 96 * scale
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;overflow:hidden;width:{win_w}px;height:{win_h}px;background:#fff}}
iframe{{border:0;position:absolute;top:0;left:{left:.2f}px;width:{wrap_w*96:.2f}px;height:{wrap_h*96:.2f}px;
transform:scale({scale:.5f});transform-origin:0 0}}
</style></head><body><iframe src="{file_url(cover_html)}" scrolling="no"></iframe></body></html>"""
    out = os.path.join(OUT, f"{slug}.png")
    ok = shoot(html, out, win_w, win_h)
    print(("OK   " if ok else "FAIL ") + out, f"{win_w}x{win_h}")


BRAND_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="12" fill="#0B2545"/>
<rect y="40" width="64" height="12" fill="#FFD23F"/>
<circle cx="32" cy="27" r="11" fill="#FFD23F"/>
<ellipse cx="32" cy="27" rx="22" ry="7" fill="none" stroke="#FFFFFF" stroke-width="2.5" transform="rotate(-18 32 27)"/>
</svg>"""


def render_brand():
    logo = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:512px;height:512px;overflow:hidden}} svg{{width:512px;height:512px;display:block}}
</style></head><body>{BRAND_SVG}</body></html>"""
    print("logo", shoot(logo, os.path.join(OUT, "logo.png"), 512, 512))
    og = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:1200px;height:630px;overflow:hidden;background:#0B2545;font-family:Roboto,Arial,sans-serif;color:#fff}}
.band{{position:absolute;left:0;top:380px;width:1200px;height:110px;background:#FFD23F;color:#000;font-weight:700;
font-size:44px;line-height:110px;text-align:center;letter-spacing:.03em}}
h1{{position:absolute;left:80px;top:96px;margin:0;font-size:104px;font-weight:700;color:#FFD23F;line-height:1.1}}
p{{position:absolute;left:84px;top:236px;margin:0;font-size:40px;font-weight:700;width:820px;line-height:1.3}}
.foot{{position:absolute;left:0;top:520px;width:1200px;text-align:center;font-size:32px;font-weight:400;color:#fff}}
svg{{position:absolute;right:70px;top:80px;width:200px;height:200px}}
</style></head><body><h1>Bright Orbit</h1><p>Large-print puzzles for adults</p>
{BRAND_SVG}<div class="band">WORD SEARCH &bull; SUDOKU &bull; LOGIC &bull; CRYPTOGRAM</div>
<div class="foot">Printable puzzle packs and books, with every answer</div></body></html>"""
    print("og", shoot(og, os.path.join(OUT, "og-default.png"), 1200, 630))
    with open(os.path.join(HERE, "static", "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(BRAND_SVG)


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(HERE, "data", "products.json"), encoding="utf-8") as f:
        data = json.load(f)
    only = set(sys.argv[1:])
    for p in data["products"]:
        if only and p["slug"] not in only:
            continue
        cov = p.get("cover_source")
        if not cov:
            continue
        render_cover(p["slug"], os.path.join(ROOT, cov), p["trim_width_in"])
    if not only:
        render_brand()


if __name__ == "__main__":
    main()
