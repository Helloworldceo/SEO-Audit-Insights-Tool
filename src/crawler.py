"""Fetches pages for SEO analysis: respects robots.txt, discovers internal
links for an optional shallow crawl, and captures the raw response data
each check needs (status, headers, timing, HTML).
"""

from __future__ import annotations

import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "SEOAuditTool/1.0 (+https://github.com/Helloworldceo/seo-audit-insights-tool)"
REQUEST_TIMEOUT = 15
FETCH_RETRIES = 1
POLITE_DELAY_SECONDS = 0.6
MAX_CRAWL_PAGES = 15


@dataclass
class PageFetch:
    url: str
    status_code: int | None
    html: str | None
    fetch_ms: float
    content_length_bytes: int
    error: str | None = None


@dataclass
class RobotsInfo:
    robots_txt_found: bool
    sitemap_urls: list[str] = field(default_factory=list)
    url_allowed: bool = True
    _parser: urllib.robotparser.RobotFileParser | None = field(default=None, repr=False)

    def allows(self, url: str) -> bool:
        if self._parser is None:
            return True
        return self._parser.can_fetch(USER_AGENT, url)


def _normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def check_robots(url: str) -> RobotsInfo:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        resp = requests.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        if resp.status_code != 200:
            return RobotsInfo(robots_txt_found=False)
        rp.parse(resp.text.splitlines())
        sitemaps = [line.split(":", 1)[1].strip() for line in resp.text.splitlines() if line.lower().startswith("sitemap:")]
        allowed = rp.can_fetch(USER_AGENT, url)
        return RobotsInfo(robots_txt_found=True, sitemap_urls=sitemaps, url_allowed=allowed, _parser=rp)
    except requests.RequestException:
        return RobotsInfo(robots_txt_found=False)


def check_sitemap_common_location(url: str) -> bool:
    parsed = urlparse(url)
    sitemap_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    try:
        resp = requests.head(sitemap_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 405:  # some servers reject HEAD; fall back to GET
            resp = requests.get(sitemap_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def fetch_page(url: str) -> PageFetch:
    start = time.monotonic()
    last_error: Exception | None = None

    for attempt in range(FETCH_RETRIES + 1):
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
            elapsed_ms = (time.monotonic() - start) * 1000
            return PageFetch(
                url=url,
                status_code=resp.status_code,
                html=resp.text if resp.ok else None,
                fetch_ms=elapsed_ms,
                content_length_bytes=len(resp.content),
                error=None if resp.ok else f"HTTP {resp.status_code}",
            )
        except requests.RequestException as e:
            last_error = e
            if attempt < FETCH_RETRIES:
                time.sleep(1)

    elapsed_ms = (time.monotonic() - start) * 1000
    return PageFetch(url=url, status_code=None, html=None, fetch_ms=elapsed_ms, content_length_bytes=0, error=str(last_error))


def discover_internal_links(html: str, base_url: str, limit: int) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    base_domain = urlparse(base_url).netloc
    seen: set[str] = set()
    links: list[str] = []

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        full_url = urljoin(base_url, href).split("#")[0]
        parsed = urlparse(full_url)
        if parsed.netloc != base_domain or full_url in seen or full_url == base_url:
            continue
        seen.add(full_url)
        links.append(full_url)
        if len(links) >= limit:
            break

    return links


def crawl(url: str, shallow_crawl: bool = False, max_pages: int = MAX_CRAWL_PAGES) -> tuple[list[PageFetch], RobotsInfo]:
    """Fetch the given URL, optionally following same-domain internal links
    one level deep, up to max_pages total. Respects robots.txt."""
    url = _normalize_url(url)
    robots = check_robots(url)

    pages: list[PageFetch] = []
    root = fetch_page(url)
    pages.append(root)

    if shallow_crawl and root.html and robots.url_allowed:
        remaining = max(0, max_pages - 1)
        candidate_links = discover_internal_links(root.html, url, limit=remaining)
        for link in candidate_links:
            if not robots.allows(link):
                continue
            time.sleep(POLITE_DELAY_SECONDS)
            pages.append(fetch_page(link))

    return pages, robots
