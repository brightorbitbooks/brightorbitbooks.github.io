# Deploying the Bright Orbit site

The site is finished and builds locally into `site/docs/`. Nothing has been uploaded, published or registered. It will be hosted on **GitHub Pages** (no cost on a public repository).

Steps marked **OWNER** need you: they involve creating accounts, signing in, approving permissions or paying. Claude never types your passwords or verification codes. Steps marked **CLAUDE** Claude can do from this computer once you've done the step before.

Time needed from you: about 20-30 minutes in total.

---

## Part A: GitHub account and hosting

1. **OWNER: create the GitHub account** at https://github.com/signup.
   - Choose the username carefully: the site address will be `https://<username>.github.io/`. A brand-like name (for example `brightorbit` or `brightorbitbooks`, if available) looks better than a personal one, and keeps your real name off the site.
   - Use your own email and a password from your password manager.
   - Verify the email address GitHub sends you.
   - **Turn on two-factor authentication** when GitHub asks (it now requires it for most accounts). Use an authenticator app or passkey, and save the recovery codes somewhere safe.
   - Then tell Claude the username.

2. **CLAUDE: install Git and the GitHub CLI** with `winget` (official Microsoft package manager; packages `Git.Git` and `GitHub.cli`). Claude will ask first, because this downloads and installs software.
   - **OWNER:** click **Yes** on the Windows "allow this app to make changes" prompt if one appears.

3. **CLAUDE: start the sign-in** with `gh auth login --web`. It shows a one-time code and opens github.com/login/device.
   - **OWNER:** in the browser, sign in to GitHub yourself, enter the code, and click **Authorize GitHub CLI** (this is the OAuth approval). Approve the 2FA prompt if asked.

4. **CLAUDE: set the final address and rebuild.**
   ```
   cd site
   py build.py --base-url https://<username>.github.io
   py check.py
   ```
   The repository **must** be named `<username>.github.io` so the site sits at the root of the domain. `robots.txt`, `llms.txt`, `sitemap.xml` and the IndexNow key file only work at the root.

5. **CLAUDE: create the public repository `<username>.github.io`, push the `site/` folder to it** (the repository root = the contents of `site/`), and turn on Pages with source **Deploy from a branch → main → /docs** (via `gh api`). The first deploy takes a few minutes. Claude then checks that the home page, `robots.txt`, `llms.txt`, `sitemap.xml` and the key file load.
   - The repository is public. It contains no personal details: no real name, no email, no keys other than the public IndexNow key (which is meant to be public). The owner-name check list lives only in `.private/`, which is git-ignored.

## Part B: Search engines

6. **OWNER: verify Google Search Console** at https://search.google.com/search-console.
   - Sign in with your Google account, click **Add property**, choose **URL prefix**, and enter `https://<username>.github.io/`.
   - Choose the **HTML tag** method. Copy only the `content="..."` value and send it to Claude.
   - **CLAUDE:** runs `py build.py --set site google_site_verification=<value>`, rebuilds and pushes. The tag goes into every page's `<head>` (the placeholder is in `templates/base.html`).
   - **OWNER:** click **Verify** in Search Console.
   - (The **Domain** property with a DNS TXT record only works with your own domain; see Part C.)

7. **OWNER: verify Bing Webmaster Tools** at https://www.bing.com/webmasters.
   - Easiest: sign in and choose **Import from Google Search Console**, then approve the Google permission prompt (OAuth). This copies the verified site and sitemap.
   - Or: add the site manually, choose the **meta tag** option and send Claude the `content` value of the `msvalidate.01` tag. Claude runs `py build.py --set site bing_msvalidate=<value>`, rebuilds and pushes, then you click **Verify**.

8. **Submit the sitemap** `https://<username>.github.io/sitemap.xml` in both tools (Search Console → Sitemaps; Bing → Sitemaps).
   - **CLAUDE** can do this in your browser once you are signed in to both tools, or **OWNER** can paste the URL in (one field each). `robots.txt` also lists the sitemap, so crawlers find it either way.

9. **CLAUDE: ping IndexNow** (no account needed; Bing and other IndexNow engines share it):
   ```
   py indexnow.py --dry-run
   py indexnow.py
   ```
   Expect `HTTP 200` or `202`. Run it again only after pages change (for example after adding an Amazon link).

## Part C (optional): your own domain

10. **OWNER: buy a domain** (for example `brightorbitbooks.com`) from a registrar of your choice. This costs money, so it is your decision and your payment. Turn on the registrar's free WHOIS privacy so your name and address aren't public.
    - Decide **before** step 6 if you can. Changing the address later means re-verifying in Search Console and Bing.
11. **OWNER (with Claude's instructions on screen): add DNS records** at the registrar:
    - `www` → CNAME → `<username>.github.io`
    - apex (`@`) → A records `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` (GitHub Pages; confirm against GitHub's "Managing a custom domain" help page at the time)
    - Optionally a TXT record to verify the domain in GitHub settings (protects against takeover), and a TXT record for a Google **Domain** property.
12. **CLAUDE:** `py build.py --base-url https://www.<domain> --set site custom_domain=www.<domain>` (writes `docs/CNAME`), push, tick **Enforce HTTPS** in Pages settings once the certificate is issued, then redo steps 6-9 for the new address.

---

## Later: when an Amazon listing goes live

**CLAUDE** (no owner step needed, except telling Claude the ASIN or link if Claude can't read it from KDP):
```
cd site
py build.py --set large-print-sudoku-for-adults-vol-1 asin=B0XXXXXXXX amazon_url=https://www.amazon.com/dp/B0XXXXXXXX
py check.py
```
Then push and run `py indexnow.py`. This adds the **Buy on Amazon** button, switches the status to "Available on Amazon", adds `Product` + `Offer` JSON-LD, and updates `sitemap.xml`, `llms.txt` and `llms-full.txt`. The kids' book already has its ISBN (9798150083158); add an ISBN for other books with `isbn=...` once KDP assigns it.

Other common edits, all in `data/products.json` or via `--set`:
- A coming-soon book becomes ready: `--set <slug> status=in_review list_price=13.99 show_price=true`
- FOUNDING50 used up: `--set faceless-explainer-skill-pack founding_code.active=false`
- New cover art: `py render_covers.py <slug>` then rebuild.

## Summary: who does what

| # | Step | Who |
|---|---|---|
| 1 | Create GitHub account, verify email, turn on 2FA | **OWNER** |
| 2 | Install Git + GitHub CLI | CLAUDE (OWNER clicks Yes on the Windows prompt) |
| 3 | Authorize GitHub CLI (device code + OAuth approval) | **OWNER** |
| 4-5 | Set address, rebuild, check, create repo, push, enable Pages | CLAUDE |
| 6 | Google Search Console: add property, copy tag value, click Verify | **OWNER** (CLAUDE adds the tag) |
| 7 | Bing Webmaster Tools: import from Google or meta tag, approve | **OWNER** (CLAUDE adds the tag if needed) |
| 8 | Submit sitemap | CLAUDE in your signed-in browser, or OWNER |
| 9 | IndexNow ping | CLAUDE |
| 10-11 | Buy domain, add DNS records (optional) | **OWNER** |
| 12 | Point the site at the domain, rebuild, re-submit | CLAUDE |
