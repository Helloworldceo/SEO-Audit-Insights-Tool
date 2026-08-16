"""Extracts on-page SEO signals from a fetched page's HTML.

Each check returns plain facts (lengths, counts, booleans) — scoring
judgment is kept separate in scoring.py so the two can be reasoned about
and tested independently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.parse import urlparse

from bs4 import BeautifulSoup


@dataclass
class PageAnalysis:
    url: str
    title: str | None
    title_length: int
    meta_description: str | None
    meta_description_length: int
    h1_count: int
    h1_texts: list[str]
    heading_sequence: list[str]  # e.g. ["h1", "h2", "h2", "h3"]
    heading_hierarchy_ok: bool
    image_count: int
    images_missing_alt: int
    canonical_url: str | None
    canonical_matches_url: bool
    has_viewport_meta: bool
    has_robots_noindex: bool
    og_title_present: bool
    og_description_present: bool
    og_image_present: bool
    has_structured_data: bool
    internal_link_count: int
    external_link_count: int
    empty_href_link_count: int
    word_count: int
    is_https: bool
    script_count: int
    stylesheet_count: int


def _text_len(s: str | None) -> int:
    return len(s.strip()) if s else 0


def _check_heading_hierarchy(sequence: list[str]) -> bool:
    """A hierarchy is 'ok' if the page starts at H1 and headings never jump
    down more than one level at a time (e.g. H1 -> H3 with no H2 in between,
    or opening straight on H3 with no H1/H2 at all, are both violations)."""
    if not sequence:
        return True
    levels = [int(tag[1]) for tag in sequence]
    if levels[0] != 1:
        return False
    for i in range(1, len(levels)):
        if levels[i] > levels[i - 1] + 1:
            return False
    return True


def analyze_page(url: str, html: str) -> PageAnalysis:
    soup = BeautifulSoup(html, "html.parser")
    parsed_url = urlparse(url)
    domain = parsed_url.netloc

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None

    meta_desc_tag = soup.find("meta", attrs={"name": "description"})
    meta_description = meta_desc_tag.get("content", "").strip() if meta_desc_tag else None

    h1_tags = soup.find_all("h1")
    heading_sequence = [h.name for h in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]

    images = soup.find_all("img")
    images_missing_alt = sum(1 for img in images if not img.get("alt", "").strip())

    canonical_tag = soup.find("link", rel="canonical")
    canonical_url = canonical_tag.get("href", "").strip() if canonical_tag else None
    canonical_matches = bool(canonical_url) and canonical_url.rstrip("/") == url.rstrip("/")

    viewport_tag = soup.find("meta", attrs={"name": "viewport"})

    robots_meta = soup.find("meta", attrs={"name": "robots"})
    has_noindex = bool(robots_meta and "noindex" in robots_meta.get("content", "").lower())

    og_title = soup.find("meta", property="og:title")
    og_description = soup.find("meta", property="og:description")
    og_image = soup.find("meta", property="og:image")

    structured_data = soup.find_all("script", type="application/ld+json")
    has_structured_data = False
    for tag in structured_data:
        try:
            json.loads(tag.string or "")
            has_structured_data = True
            break
        except (ValueError, TypeError):
            continue

    internal_links, external_links, empty_hrefs = 0, 0, 0
    for a in soup.find_all("a"):
        href = a.get("href", "").strip()
        if not href or href == "#":
            empty_hrefs += 1
            continue
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        if href.startswith("http"):
            link_domain = urlparse(href).netloc
            if link_domain == domain:
                internal_links += 1
            else:
                external_links += 1
        else:
            internal_links += 1

    body = soup.find("body")
    word_count = len(body.get_text(separator=" ", strip=True).split()) if body else 0

    return PageAnalysis(
        url=url,
        title=title,
        title_length=_text_len(title),
        meta_description=meta_description,
        meta_description_length=_text_len(meta_description),
        h1_count=len(h1_tags),
        h1_texts=[h.get_text(strip=True) for h in h1_tags],
        heading_sequence=heading_sequence,
        heading_hierarchy_ok=_check_heading_hierarchy(heading_sequence),
        image_count=len(images),
        images_missing_alt=images_missing_alt,
        canonical_url=canonical_url,
        canonical_matches_url=canonical_matches,
        has_viewport_meta=bool(viewport_tag),
        has_robots_noindex=has_noindex,
        og_title_present=bool(og_title),
        og_description_present=bool(og_description),
        og_image_present=bool(og_image),
        has_structured_data=has_structured_data,
        internal_link_count=internal_links,
        external_link_count=external_links,
        empty_href_link_count=empty_hrefs,
        word_count=word_count,
        is_https=parsed_url.scheme == "https",
        script_count=len(soup.find_all("script")),
        stylesheet_count=len(soup.find_all("link", rel="stylesheet")),
    )
