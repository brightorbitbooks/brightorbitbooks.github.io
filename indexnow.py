"""Tell IndexNow-enabled search engines (Bing, Yandex, Seznam, Naver and others) about every page.

No account is needed. It only works once the site is live on its final domain, because the
search engine fetches https://<host>/<key>.txt to confirm you control the site.

  py indexnow.py            submit every URL in docs/sitemap.xml
  py indexnow.py --dry-run  print the request without sending it

Protocol: https://www.indexnow.org/documentation (POST JSON with host, key, keyLocation, urlList;
up to 10,000 URLs per request). Responses: 200 OK, 202 accepted/key pending,
400 bad request, 403 key not valid, 422 URLs not on this host, 429 too many requests.
Submit again only when pages change; don't resubmit unchanged URLs on a schedule.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.dom.minidom
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ENDPOINT = "https://api.indexnow.org/IndexNow"
MEANING = {200: "OK, URLs submitted", 202: "Accepted; key validation pending", 400: "Bad request",
           403: "Key not valid (is the key file live at the keyLocation?)",
           422: "URLs don't belong to the host, or key doesn't match", 429: "Too many requests"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with open(os.path.join(HERE, "data", "products.json"), encoding="utf-8") as f:
        site = json.load(f)["site"]
    base = site["base_url"].rstrip("/")
    key = site.get("indexnow_key", "")
    if "REPLACE-ME" in base:
        sys.exit("base_url is still the placeholder. Run build.py --base-url <final address> first.")
    if not key:
        sys.exit("No IndexNow key. Run build.py once to generate it.")
    if urlparse(base).path not in ("", "/"):
        sys.exit("IndexNow and robots.txt need the site at the root of its host (e.g. name.github.io or a custom domain).")

    with open(os.path.join(HERE, "docs", "sitemap.xml"), encoding="utf-8") as f:
        doc = xml.dom.minidom.parseString(f.read())
    urls = [n.firstChild.data.strip() for n in doc.getElementsByTagName("loc")]
    host = urlparse(base).netloc
    payload = {"host": host, "key": key, "keyLocation": f"{base}/{key}.txt", "urlList": urls[:10000]}
    body = json.dumps(payload).encode("utf-8")
    print(f"{len(urls)} URLs for {host}; key file {payload['keyLocation']}")
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "bright-orbit-indexnow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    print(f"HTTP {code}: {MEANING.get(code, 'unexpected response')}")
    sys.exit(0 if code in (200, 202) else 1)


if __name__ == "__main__":
    main()
