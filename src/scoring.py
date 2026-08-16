"""Weighted SEO scoring rubric, built from scratch (not a wrapper around
Lighthouse or any third-party audit API). Each category returns its own
score/max plus a plain-language note, so the breakdown is inspectable and
the LLM step can ground its recommendations in concrete numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

from analyzer import PageAnalysis
from crawler import RobotsInfo

IDEAL_TITLE_RANGE = (50, 60)
ACCEPTABLE_TITLE_RANGE = (30, 70)
IDEAL_DESCRIPTION_RANGE = (120, 160)
ACCEPTABLE_DESCRIPTION_RANGE = (70, 200)
MIN_GOOD_WORD_COUNT = 300


@dataclass
class CategoryScore:
    name: str
    score: float
    max_score: float
    note: str


@dataclass
class PageScoreCard:
    url: str
    categories: list[CategoryScore]
    total_score: float
    total_max: float

    @property
    def percentage(self) -> float:
        return round(self.total_score / self.total_max * 100, 1) if self.total_max else 0.0


def _graduated_range_score(value: int, ideal: tuple[int, int], acceptable: tuple[int, int], max_score: float) -> float:
    if ideal[0] <= value <= ideal[1]:
        return max_score
    if acceptable[0] <= value <= acceptable[1]:
        return round(max_score * 0.55, 1)
    if value == 0:
        return 0.0
    return round(max_score * 0.2, 1)


def score_title(page: PageAnalysis) -> CategoryScore:
    if not page.title:
        return CategoryScore("Title tag", 0, 15, "Missing entirely — every page needs a unique <title>.")
    score = _graduated_range_score(page.title_length, IDEAL_TITLE_RANGE, ACCEPTABLE_TITLE_RANGE, 15)
    note = f"{page.title_length} characters (ideal: {IDEAL_TITLE_RANGE[0]}-{IDEAL_TITLE_RANGE[1]})."
    return CategoryScore("Title tag", score, 15, note)


def score_meta_description(page: PageAnalysis) -> CategoryScore:
    if not page.meta_description:
        return CategoryScore("Meta description", 0, 10, "Missing — search engines will auto-generate a snippet instead.")
    score = _graduated_range_score(page.meta_description_length, IDEAL_DESCRIPTION_RANGE, ACCEPTABLE_DESCRIPTION_RANGE, 10)
    note = f"{page.meta_description_length} characters (ideal: {IDEAL_DESCRIPTION_RANGE[0]}-{IDEAL_DESCRIPTION_RANGE[1]})."
    return CategoryScore("Meta description", score, 10, note)


def score_headings(page: PageAnalysis) -> CategoryScore:
    score = 0.0
    notes = []
    if page.h1_count == 1:
        score += 5
        notes.append("exactly one H1 (good)")
    elif page.h1_count == 0:
        notes.append("no H1 found")
    else:
        score += 2
        notes.append(f"{page.h1_count} H1 tags (should be exactly 1)")

    if page.heading_hierarchy_ok:
        score += 5
        notes.append("heading levels don't skip (good)")
    else:
        notes.append("heading levels skip (e.g. H1 straight to H3)")

    return CategoryScore("Heading structure", score, 10, "; ".join(notes) + ".")


def score_images(page: PageAnalysis) -> CategoryScore:
    if page.image_count == 0:
        return CategoryScore("Image alt text", 10, 10, "No images on the page.")
    with_alt = page.image_count - page.images_missing_alt
    ratio = with_alt / page.image_count
    score = round(10 * ratio, 1)
    note = f"{with_alt}/{page.image_count} images have alt text."
    return CategoryScore("Image alt text", score, 10, note)


def score_canonical(page: PageAnalysis) -> CategoryScore:
    if not page.canonical_url:
        return CategoryScore("Canonical tag", 0, 5, "No canonical tag found.")
    if page.canonical_matches_url:
        return CategoryScore("Canonical tag", 5, 5, "Present and matches this URL.")
    return CategoryScore("Canonical tag", 2.5, 5, f"Present but points elsewhere ({page.canonical_url}).")


def score_open_graph(page: PageAnalysis) -> CategoryScore:
    present = sum([page.og_title_present, page.og_description_present, page.og_image_present])
    score = round(present / 3 * 10, 1)
    note = f"{present}/3 Open Graph tags present (title, description, image)."
    return CategoryScore("Open Graph / social sharing", score, 10, note)


def score_robots_and_sitemap(robots: RobotsInfo, sitemap_found: bool, page: PageAnalysis) -> CategoryScore:
    score, notes = 0.0, []
    if robots.robots_txt_found:
        score += 3
        notes.append("robots.txt found")
    else:
        notes.append("robots.txt not found")

    if sitemap_found or robots.sitemap_urls:
        score += 4
        notes.append("sitemap found")
    else:
        notes.append("no sitemap found at /sitemap.xml or in robots.txt")

    if not page.has_robots_noindex:
        score += 3
        notes.append("not blocked by noindex")
    else:
        notes.append("page has a noindex directive — it will not be indexed")

    return CategoryScore("Robots.txt & sitemap", score, 10, "; ".join(notes) + ".")


def score_https(page: PageAnalysis) -> CategoryScore:
    return CategoryScore("HTTPS", 5 if page.is_https else 0, 5, "Served over HTTPS." if page.is_https else "Not served over HTTPS.")


def score_mobile_viewport(page: PageAnalysis) -> CategoryScore:
    return CategoryScore(
        "Mobile viewport",
        5 if page.has_viewport_meta else 0,
        5,
        "Viewport meta tag present." if page.has_viewport_meta else "No viewport meta tag — page may not be mobile-friendly.",
    )


def score_content_length(page: PageAnalysis) -> CategoryScore:
    if page.word_count >= MIN_GOOD_WORD_COUNT:
        return CategoryScore("Content length", 10, 10, f"{page.word_count} words (>= {MIN_GOOD_WORD_COUNT} is generally healthy).")
    ratio = page.word_count / MIN_GOOD_WORD_COUNT
    score = round(10 * min(ratio, 1), 1)
    return CategoryScore("Content length", score, 10, f"{page.word_count} words — thin content (target >= {MIN_GOOD_WORD_COUNT}).")


def score_structured_data(page: PageAnalysis) -> CategoryScore:
    return CategoryScore(
        "Structured data",
        5 if page.has_structured_data else 0,
        5,
        "Valid JSON-LD structured data found." if page.has_structured_data else "No structured data (JSON-LD) found.",
    )


def score_link_hygiene(page: PageAnalysis) -> CategoryScore:
    total_links = page.internal_link_count + page.external_link_count + page.empty_href_link_count
    if total_links == 0:
        return CategoryScore("Link hygiene", 5, 5, "No links found on the page.")
    bad_ratio = page.empty_href_link_count / total_links
    score = round(5 * (1 - bad_ratio), 1)
    note = f"{page.empty_href_link_count} empty/placeholder links out of {total_links} total."
    return CategoryScore("Link hygiene", score, 5, note)


def score_page(page: PageAnalysis, robots: RobotsInfo, sitemap_found: bool) -> PageScoreCard:
    categories = [
        score_title(page),
        score_meta_description(page),
        score_headings(page),
        score_images(page),
        score_canonical(page),
        score_open_graph(page),
        score_robots_and_sitemap(robots, sitemap_found, page),
        score_https(page),
        score_mobile_viewport(page),
        score_content_length(page),
        score_structured_data(page),
        score_link_hygiene(page),
    ]
    total_score = sum(c.score for c in categories)
    total_max = sum(c.max_score for c in categories)
    return PageScoreCard(url=page.url, categories=categories, total_score=total_score, total_max=total_max)
