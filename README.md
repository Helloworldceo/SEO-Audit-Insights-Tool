# SEO Audit & Insights Tool

A Streamlit app that crawls a URL (optionally a few internal links deep), scores it against
a weighted on-page SEO rubric built entirely from scratch — no Lighthouse or third-party
audit API — and drafts prioritized, plain-language fix recommendations via an LLM.

## What it checks

Title tag length, meta description length, heading hierarchy (single H1, no skipped levels),
image alt-text coverage, canonical tag correctness, Open Graph tags, robots.txt/sitemap
presence, HTTPS, mobile viewport meta tag, content length, structured data (JSON-LD), and
link hygiene (empty/placeholder links) — 12 categories, weighted to 100 points total.

Every category returns a concrete score, a max, and a plain-language note explaining *why* —
the scoring logic (`src/scoring.py`) is fully inspectable, not a black box.

## Real-world validation

Tested live against real sites, including my own:

| Site | Score | Notable finding |
|---|---|---|
| [dawit-abdisa.netlify.app](https://dawit-abdisa.netlify.app) (my portfolio) | 83.7% | Canonical tag still pointed at an old GitHub Pages URL instead of the current domain — genuine bug the audit caught |
| [movie-tracker-mauve-six.vercel.app](https://movie-tracker-mauve-six.vercel.app) | 60.7% | No Open Graph tags, no structured data, thin homepage content — legitimately weaker, correctly scored lower |

The scoring rubric distinguishes real, meaningfully different sites rather than clustering
everything near the same score — see `tests/test_pipeline.py` for the offline version of
this same good-page-vs-bad-page distinction, run against fixture HTML.

## Tech stack

Python · Streamlit · BeautifulSoup (HTML parsing) · `requests` · Plotly · DeepSeek
(OpenAI-compatible API) for the recommendations.

## Running it

```bash
pip install -r requirements.txt
cp .env.example .env   # optional — add DEEPSEEK_API_KEY to enable AI recommendations
streamlit run app.py
```

Without a `DEEPSEEK_API_KEY`, everything works except the "Generate recommendations" button,
which shows an example of the intended output instead of calling the API.

## Project structure

```
app.py                  Streamlit app (UI, wiring)
src/crawler.py          Fetches pages, respects robots.txt, discovers internal links
src/analyzer.py         Extracts SEO signals from a page's HTML (facts only, no judgment)
src/scoring.py          Weighted scoring rubric (judgment, kept separate from extraction)
src/llm_recommend.py    LLM-drafted, prioritized fix recommendations
tests/test_pipeline.py  Offline smoke tests using local HTML fixtures (no live network calls)
```

Run the tests with:

```bash
python3 tests/test_pipeline.py
```

## Notes

- Respects `robots.txt` for both the root URL and any internally-discovered links before
  fetching them, with a polite delay between requests during a shallow crawl.
- The crawler and scoring logic are deliberately separated (`analyzer.py` returns plain facts,
  `scoring.py` applies judgment) so the rubric can be adjusted or tested independently of the
  HTML-parsing logic.
