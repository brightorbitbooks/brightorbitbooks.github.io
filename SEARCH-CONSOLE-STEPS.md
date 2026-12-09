# Google Search Console and Bing Webmaster Tools: steps for the owner

Written by Signal Tower, 2026-12-09. Site: `https://brightorbitbooks.github.io/`

Time needed: about 10 minutes. You need your Google sign-in. Claude has not signed in, created anything or clicked Verify anywhere. These steps are yours.

## What is already prepared (checked live on 2026-12-09)

| Item | Address | Status |
|---|---|---|
| Google verification file | `https://brightorbitbooks.github.io/google7fd0cd5e474a58e2.html` | Live, returns 200. It is in `site/static/`, so every build keeps it. |
| Sitemap | `https://brightorbitbooks.github.io/sitemap.xml` | Live, returns 200, 34 pages |
| robots.txt | `https://brightorbitbooks.github.io/robots.txt` | Live. It allows all crawlers and names the sitemap. |
| IndexNow key (Bing and others) | `https://brightorbitbooks.github.io/d670681a0acb45ca1a99fbff4baaef5b.txt` | Live. No account needed. |
| Meta-tag slots | `site/data/products.json`: `google_site_verification`, `bing_msvalidate` | Empty. These are only needed if a step below asks for a tag. |

An older status note says Search Console was already verified and the sitemap sent. Claude cannot confirm that without your sign-in, so step 1 checks it first.

## Google Search Console (needs your Google sign-in)

1. Go to https://search.google.com/search-console and sign in with the Google account you use for the business.
2. Open the property list (top left). **If `https://brightorbitbooks.github.io/` is already there**, open it and go to step 6.
3. If it is not there, click **Add property**. Choose **URL prefix** (the right-hand box), not Domain. Type `https://brightorbitbooks.github.io/` and click **Continue**.
4. Google shows the verification methods. Open **HTML file**.
   - **If the file name shown is `google7fd0cd5e474a58e2.html`:** it is already live. Do not download anything. Click **Verify**.
   - **If Google shows a different file name** (this happens with a different Google account): choose **HTML tag** instead. Copy only the long value inside `content="..."` and send it to Town Hall. Town Hall runs `py build.py --set site google_site_verification=<value>`, checks and pushes. Then come back and click **Verify**.
5. You should see "Ownership verified". Click **Go to property**.
6. In the left menu, click **Sitemaps**. In "Add a new sitemap", type `sitemap.xml` and click **Submit**. If `sitemap.xml` is already listed with status "Success", you do not need to submit it again.
7. Optional, 2 minutes: at the top, paste each of these into **Inspect any URL**, then click **Request indexing**. Google allows only a few requests a day, so do these first:
   - `https://brightorbitbooks.github.io/printables/`
   - `https://brightorbitbooks.github.io/activity-directors/`
   - `https://brightorbitbooks.github.io/printables/winter-birds-large-print-word-search/`
   - `https://brightorbitbooks.github.io/printables/daily-large-print-sudoku-1/`

## Bing Webmaster Tools (import from Google: the quickest way)

Do this after Google shows the site as verified.

1. Go to https://www.bing.com/webmasters and sign in. Bing accepts a Microsoft, Google or Facebook account. Your Google account is the simplest.
2. Bing offers two choices. Under **Import your sites from GSC**, click **Import**.
3. A Google window asks you to let Bing read your Search Console data. Check it names Bing Webmaster Tools, then click **Allow**. This is a permission only you can give.
4. Tick `https://brightorbitbooks.github.io/` and click **Import**. Bing copies the verified site and the sitemap.
5. Open **Sitemaps** in the left menu. If `https://brightorbitbooks.github.io/sitemap.xml` is not listed, click **Submit sitemap**, paste that address and click **Submit**.

**If you would rather not connect Google to Bing:** choose **Add your site manually** instead and type `https://brightorbitbooks.github.io/`. Pick the **HTML Meta Tag** method. Copy only the value inside `content="..."` of the `msvalidate.01` tag and send it to Town Hall. Town Hall runs `py build.py --set site bing_msvalidate=<value>`, checks and pushes. Then click **Verify** in Bing and submit the sitemap as in step 5.

## After this

- Bing and other IndexNow engines get page updates through `py site/indexnow.py`. Town Hall runs it after a push. No account is needed.
- Once a week, Search Console's **Performance** report shows searches, clicks and the pages people land on. That is the number the plan's section 9 uses for search.
- Nothing here costs money. You do not need a domain of your own for a URL-prefix property.
