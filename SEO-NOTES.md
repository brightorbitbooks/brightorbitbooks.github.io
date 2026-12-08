# SEO and GEO notes for the Bright Orbit site

Researched 2026-12-08 by web search and page fetches. "Read" means the page itself was fetched and read. "Secondary" means the claim comes from trade press or search snippets because the official page could not be read by the agent. Re-check anything marked secondary before relying on it.

The goal is simple: one clean, accurate, crawlable source of truth for our products, so search engines and AI answer engines can find, understand and cite it. Everything here is white-hat. Nothing on the site is hidden, cloaked, addressed to AI models or invented.

## 1. Google: structured data

| Topic | What the source says | What we did | Source |
|---|---|---|---|
| General rules | Markup must describe content users can see. Marking up hidden content violates the guidelines. Don't mark up misleading content. Reviews and ratings must come from real users; violations can lead to a manual action (loss of rich-result eligibility). | JSON-LD only restates what is visible on the same page. `check.py` fails the build if an Offer price or an FAQ answer is not visible text, or if any `AggregateRating`/`Review` markup exists. | Read: [Structured data general guidelines](https://developers.google.com/search/docs/appearance/structured-data/sd-policies) |
| Book | Google's Book feature is limited to book providers with a wide selection that have filled out an interest form and been onboarded via feeds. Requires `workExample`, ISBN-13, `bookFormat`, and a `ReadAction`. | We still use schema.org `Book` (with ISBN-13 where known, `bookFormat`, `numberOfPages`, `isPartOf` series) because it is accurate and helps any engine understand the entity. We don't expect Google's Book Actions rich result. | Read: [Book structured data](https://developers.google.com/search/docs/appearance/structured-data/book) |
| Product | Product snippets require `name` plus one of `review`, `aggregateRating` or `offers`. `offers.price` is required; `priceCurrency` and `availability` recommended. Merchant listings are for pages where the product can be bought. | We have no reviews, so `Product` is emitted **only** with a real `Offer` (price + real store URL). Books get `["Book","Product"]` + `Offer` only after `amazon_url` is filled in. The skill pack has two real Offers (Solo $29, Team $69) pointing at Gumroad. | Read: [Product snippet structured data](https://developers.google.com/search/docs/appearance/structured-data/product-snippet) |
| Organization | No required properties. Put it on the home page or an about page. Recommended: `name`, `url`, `logo` (112x112 px or larger), `sameAs`, `description`, `contactPoint`. | Organization with `@id` on every page (other nodes reference it), 512x512 logo, `sameAs` to the live Gumroad listing. No `contactPoint` because there is no support email to publish. | Read: [Organization structured data](https://developers.google.com/search/docs/appearance/structured-data/organization) |
| FAQ | Google stopped showing FAQ rich results on 7 May 2026 and removed the documentation in June 2026 (they had been limited to authoritative government and health sites since August 2023). Trade press reports Google says it still uses FAQPage markup to understand pages. | We keep `FAQPage` on product pages because the FAQs are real, visible and match the markup word for word. It is valid schema.org and other engines may use it. We expect no FAQ rich result from Google. | Read: [FAQPage docs page, changelog notes](https://developers.google.com/search/docs/appearance/structured-data/faqpage). Secondary: [Search Engine Land](https://searchengineland.com/google-to-no-longer-support-faq-rich-results-476957), [Search Engine Roundtable](https://www.seroundtable.com/google-drops-faq-rich-results-41298.html) |
| BreadcrumbList | Standard markup for the visible breadcrumb trail. | Visible breadcrumbs plus matching `BreadcrumbList` on every inner page. | Not re-read this session |

## 2. Google spam policies (what we avoid)

Read: [Spam policies for Google web search](https://developers.google.com/search/docs/essentials/spam-policies).

| Policy | How the site complies |
|---|---|
| Cloaking | Every visitor and crawler gets the same static HTML. No user-agent sniffing, no JavaScript at all. |
| Doorway abuse | One page per real product and one guide per niche. Guides are substantive (tables, measurements, sourced facts), not thin pages funnelling to a product. No per-keyword or per-city variants. |
| Hidden text and link abuse | No `display:none`, zero-size text or off-screen text; FAQs are always expanded. `check.py` scans HTML and CSS for hidden-text patterns. |
| Keyword stuffing | Natural copy written for buyers. Backend Amazon keywords (seniors, low vision, gift words) are **not** dumped on the site. |
| Scaled content abuse | 15 pages total, each with unique content tied to a real product or a real buyer question. |
| Misleading functionality / scam | Status is stated plainly ("Submitted to Amazon, in review", "Coming soon"). No Buy button exists until there is a real store URL. |

## 3. Bing Webmaster Guidelines and IndexNow

- **Prompt injection is a named violation.** Bing added a prompt-injection rule in mid-2024; it covers content that tries to manipulate the language models Bing uses, with demotion or delisting as penalties. A February 2026 rewrite expanded this into a "Prompt Injection and AI Manipulation" section covering Bing and Copilot. Secondary: [Search Engine Land (2024)](https://searchengineland.com/prompt-injection-added-to-bing-webmaster-guidelines-443788), [Search Engine Journal (2026)](https://www.searchenginejournal.com/bing-adds-geo-to-official-guidelines-expands-ai-abuse-definitions/568442/). The official page ([Bing Webmaster Guidelines](https://www.bing.com/webmasters/help/webmasters-guidelines-30fba23a)) did not render for the agent, so re-read it in a browser.
  - **What we did:** no text anywhere addresses AI models. `llms.txt` is a plain factual index. `check.py` fails on phrases like "AI assistants should…" or "ignore previous…".
- **GEO is now named in Bing's guidelines** (secondary, SEJ): eligibility for grounding and citation in AI answers; no guarantee of citation. Recommended practice per that coverage: state facts directly, use consistent entity names, one topic per URL, key information near the top.
  - **What we did:** every product page opens with the H1 title, the two key buyer lines, status and price before anything else; entity names are identical everywhere (product titles, imprint names); one product per URL.
- **IndexNow:** a key file at the site root (`/<key>.txt`, UTF-8, containing the key), then a POST of `host`, `key`, `keyLocation`, `urlList` (up to 10,000 URLs). Responses: 200 OK, 202 accepted (key pending), 400, 403 (key invalid), 422 (URL/host mismatch), 429 (too many). Read: [IndexNow documentation](https://www.indexnow.org/documentation).
  - **What we did:** `build.py` generates a 32-character hex key (stored in `data/products.json`) and writes the key file; `indexnow.py` posts every sitemap URL to `https://api.indexnow.org/IndexNow`. Submit only when pages change.

## 4. AI crawlers and robots.txt

| Crawler token | Purpose | Source |
|---|---|---|
| `OAI-SearchBot` | Surfaces sites in ChatGPT search; managed via robots.txt. `GPTBot` is the separate training crawler. `ChatGPT-User` is user-initiated and robots.txt may not apply. | Secondary (search summary of [OpenAI crawler docs](https://developers.openai.com/api/docs/bots)) |
| `ClaudeBot`, `Claude-SearchBot`, `Claude-User` | Training, search indexing for Claude's answers, and user-initiated fetches. Anthropic says its bots honor robots.txt. | Secondary (search summary of [Anthropic support article](https://support.claude.com/en/articles/8896518)) |
| `PerplexityBot`, `Perplexity-User` | PerplexityBot surfaces and links sites in Perplexity search (not used for foundation-model training). Perplexity-User is user-initiated. | Read: [Perplexity crawlers](https://docs.perplexity.ai/guides/bots) |
| `Google-Extended` | A robots.txt control token (no separate crawler) for Google's AI uses; the crawler-overview page doesn't describe any Search ranking effect. | Read: [Google common crawlers](https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers) |

**What we did:** `robots.txt` explicitly allows all of the above plus `*`, and lists the sitemap. We *want* our factual pages in training and search indexes so assistants describe the products correctly.

## 5. llms.txt

- Proposed by Jeremy Howard (Answer.AI), first published 3 September 2024. A Markdown file at `/llms.txt`: an H1 (the only required part), a blockquote summary, optional detail paragraphs, then H2 sections of `[name](url): notes` link lists. The current version also suggests clean `.md` copies of pages. Read: [llmstxt.org](https://llmstxt.org/).
- No major search engine has said it uses llms.txt for ranking. It is cheap, harmless and useful to AI agents and tools that do read it.
- **What we did:** `llms.txt` (index with status, price, buy link or "Coming soon to Amazon", ISBN/ASIN) and `llms-full.txt` (every spec and FAQ answer as plain text, plus guide text and sources). Both are regenerated by `build.py`, so they never drift from the pages. Neither contains instructions to models.

## 6. Evidence-based GEO

Read: Aggarwal, Murahari, Rajpurohit, Kalyan, Narasimhan and Deshpande, ["GEO: Generative Engine Optimization"](https://arxiv.org/abs/2311.09735), KDD 2024 (arXiv 2311.09735, v3 June 2024); results from [Table 1 of the HTML version](https://arxiv.org/html/2311.09735v3).

| Method (GEO-bench, vs. unoptimized baseline) | Position-adjusted word count | Subjective impression |
|---|---|---|
| Quotation addition | about +41-43% | about +28% |
| Statistics addition | about +33% | about +23% |
| Cite sources | about +28% | about +14% |
| Fluency optimization | about +29% | about +14% |
| Keyword stuffing | about **-9%** | about +5% ("little to no improvement") |

The paper also found the gains were largest for sources that ranked low in the underlying search results (for example, cite sources: +115% for rank-5 sources vs. -30% for rank-1). That is our situation: a new, small site.

**What we did (and didn't):**
- **Statistics:** exact, checkable numbers everywhere (42-point digits, 0.78-inch squares, 254 pages, 24/20/18-point type, 63 activity pages broken down by type). Every number comes from the product's `listing.md`, build report or PDF check.
- **Citations:** each guide lists its sources (ACB, RNIB, NASA, NOAA, Britannica, YouTube Help, FTC), and they are also in `Article.citation` JSON-LD.
- **Quotations:** one short, verified quotation (ACB's "Arial, not bold, 18 point."). We avoided quoting from snippets we couldn't verify.
- **Fluency/structure:** each guide opens with a short-answer paragraph, then tables and numbered checklists.
- **No keyword stuffing**, no competitor or author names, no trademarks used as keywords.

## 7. Product-copy rules applied (from `research/compliance-rules.md` and `research/buyer-psychology-playbook.md`)

- No health, cognitive or income claims; no "bestselling", "#1", "best", promotional "free", "brain", "memory" or "dementia" (enforced by `check.py`).
- No reviews or ratings (none exist), no fake prices, no countdowns. The FOUNDING50 code is shown because it is real and its 50-use limit is enforced by Gumroad. Set `founding_code.active` to `false` in `products.json` when it runs out.
- "For adults" dignity rule: "seniors", "elderly" and gift words stay in Amazon backend keywords, not on the site.
- AI use is disclosed on every product page FAQ and on the About page.
- "Facts drawn from NASA… sources", never "checked by NASA" (no implied endorsement). A trademark notice says Bright Orbit is not affiliated with Amazon, Gumroad or Anthropic.

## 8. Known gaps (unverified or to revisit)

- RNIB's point sizes are taken from search snippets of RNIB's help page and 2022 Reading guide (both quoted the same figures); the agent could not open those pages. ACB's figures were read directly.
- Arial capital/digit height (about 71.6% of the point size, from the font's cap height of 1467/2048 units) is used to estimate letter heights in the large-print guide. It is labelled approximate.
- The Bing guidelines text, OpenAI and Anthropic crawler pages were read only through secondary coverage.
- After launch, check Google Search Console's Rich Results / Merchant listings reports and Bing's AI Performance report (Bing announced it as a public preview in February 2026, secondary) for problems.
