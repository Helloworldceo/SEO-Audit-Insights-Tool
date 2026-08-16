"""Smoke tests for the analyzer -> scoring pipeline, using local HTML
fixtures (no live network calls, so this runs fast and deterministically).

Run with: python3 tests/test_pipeline.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analyzer import analyze_page  # noqa: E402
from scoring import score_page  # noqa: E402
from crawler import RobotsInfo, discover_internal_links  # noqa: E402

GOOD_PAGE_HTML = """
<html>
<head>
<title>Handmade Ceramic Mugs and Bowls — Riverside Pottery Studio</title>
<meta name="description" content="Shop handmade ceramic mugs, bowls, and plates from Riverside Pottery Studio. Each piece is wheel-thrown and glazed by hand in small batches.">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="canonical" href="https://example.com/shop">
<meta property="og:title" content="Riverside Pottery Studio">
<meta property="og:description" content="Handmade ceramics, shipped worldwide.">
<meta property="og:image" content="https://example.com/og.jpg">
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "Store"}</script>
</head>
<body>
<h1>Riverside Pottery Studio</h1>
<h2>Our Collections</h2>
<p>""" + ("word " * 320) + """</p>
<h2>About the Studio</h2>
<h3>Our Process</h3>
<img src="mug.jpg" alt="Blue ceramic mug on a wooden table">
<img src="bowl.jpg" alt="Hand-thrown ceramic bowl">
<a href="/shop">Shop</a>
<a href="/about">About</a>
<a href="https://instagram.com/riversidepottery">Instagram</a>
</body>
</html>
"""

BAD_PAGE_HTML = """
<html>
<head>
<title>Home</title>
</head>
<body>
<h3>Welcome</h3>
<h1>Site</h1>
<p>Short page.</p>
<img src="a.jpg">
<img src="b.jpg">
<a href="#">Click here</a>
<a href="#">Learn more</a>
<a href="/contact">Contact</a>
</body>
</html>
"""


def test_good_page_scores_high():
    analysis = analyze_page("https://example.com/shop", GOOD_PAGE_HTML)
    robots = RobotsInfo(robots_txt_found=True, sitemap_urls=["https://example.com/sitemap.xml"])
    scorecard = score_page(analysis, robots, sitemap_found=True)

    assert scorecard.percentage >= 85, f"expected a well-optimized page to score highly, got {scorecard.percentage}%"
    assert analysis.title_length == len("Handmade Ceramic Mugs and Bowls — Riverside Pottery Studio")
    assert analysis.h1_count == 1
    assert analysis.heading_hierarchy_ok
    assert analysis.images_missing_alt == 0
    assert analysis.canonical_matches_url
    assert analysis.has_structured_data


def test_bad_page_scores_low():
    analysis = analyze_page("https://example.com/", BAD_PAGE_HTML)
    robots = RobotsInfo(robots_txt_found=False)
    scorecard = score_page(analysis, robots, sitemap_found=False)

    assert scorecard.percentage <= 40, f"expected a poorly-optimized page to score low, got {scorecard.percentage}%"
    assert analysis.h1_count == 1  # h1 exists but...
    assert not analysis.heading_hierarchy_ok  # ...h3 appears before it, so hierarchy is broken
    assert analysis.images_missing_alt == 2
    assert analysis.empty_href_link_count == 2
    assert not analysis.has_structured_data


def test_good_page_beats_bad_page():
    good = score_page(
        analyze_page("https://example.com/shop", GOOD_PAGE_HTML),
        RobotsInfo(robots_txt_found=True, sitemap_urls=["https://example.com/sitemap.xml"]),
        sitemap_found=True,
    )
    bad = score_page(
        analyze_page("https://example.com/", BAD_PAGE_HTML),
        RobotsInfo(robots_txt_found=False),
        sitemap_found=False,
    )
    assert good.percentage > bad.percentage


def test_missing_title_and_description_score_zero_in_their_category():
    html = "<html><head></head><body><h1>x</h1></body></html>"
    analysis = analyze_page("https://example.com/", html)
    scorecard = score_page(analysis, RobotsInfo(robots_txt_found=False), sitemap_found=False)
    title_cat = next(c for c in scorecard.categories if c.name == "Title tag")
    desc_cat = next(c for c in scorecard.categories if c.name == "Meta description")
    assert title_cat.score == 0
    assert desc_cat.score == 0


def test_discover_internal_links_filters_correctly():
    html = """
    <html><body>
    <a href="/page1">Internal 1</a>
    <a href="https://example.com/page2">Internal 2 (absolute)</a>
    <a href="https://other.com/page">External</a>
    <a href="mailto:test@example.com">Email</a>
    <a href="#section">Anchor only</a>
    <a href="/page1">Duplicate</a>
    </body></html>
    """
    links = discover_internal_links(html, "https://example.com/", limit=10)
    assert "https://example.com/page1" in links
    assert "https://example.com/page2" in links
    assert not any("other.com" in link for link in links)
    assert len(links) == 2  # duplicates and non-internal links excluded


if __name__ == "__main__":
    tests = [
        test_good_page_scores_high,
        test_bad_page_scores_low,
        test_good_page_beats_bad_page,
        test_missing_title_and_description_score_zero_in_their_category,
        test_discover_internal_links_filters_correctly,
    ]
    for t in tests:
        t()
        print(f"PASS  {t.__name__}")
    print(f"\n{len(tests)} tests passed.")
