"""Drafts prioritized, plain-language SEO recommendations from a page's
score breakdown — grounded strictly in the actual findings, never inventing
issues the audit didn't detect.

Uses DeepSeek's OpenAI-compatible chat API. Requires DEEPSEEK_API_KEY.
"""

from __future__ import annotations

import os

from openai import OpenAI

from scoring import PageScoreCard

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

SYSTEM_PROMPT = """You are an SEO consultant reviewing an automated on-page audit for a client. \
You are only given the category scores and notes from that audit — you have not seen the page \
yourself, so do not invent details (content topics, competitors, keywords) beyond what the audit \
data shows. Write a short overall assessment (2-3 sentences), then a prioritized list of the \
3-5 highest-impact fixes as a bulleted list, ordered by the categories with the most lost points \
first. Be specific and actionable, referencing the actual numbers given."""


def _build_prompt(scorecard: PageScoreCard) -> str:
    lines = [f"URL: {scorecard.url}", f"Overall score: {scorecard.percentage}% ({scorecard.total_score}/{scorecard.total_max})", ""]
    lines.append("Category breakdown (score/max — note):")
    for cat in sorted(scorecard.categories, key=lambda c: c.max_score - c.score, reverse=True):
        lines.append(f"- {cat.name}: {cat.score}/{cat.max_score} — {cat.note}")
    return "\n".join(lines)


def generate_recommendations(scorecard: PageScoreCard) -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY is not set. Add it to a .env file or your environment "
            "to enable AI-generated recommendations."
        )

    client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_prompt(scorecard)},
        ],
        temperature=0.4,
        max_tokens=450,
    )
    return response.choices[0].message.content.strip()


FALLBACK_EXAMPLE = """*(Example output shown below — set `DEEPSEEK_API_KEY` to generate live \
recommendations from this page's actual audit results.)*

This page scores 68% overall, held back mainly by a missing meta description and incomplete \
image alt text. Structural fundamentals (HTTPS, mobile viewport, heading hierarchy) are solid, \
so the fastest wins are content-level metadata rather than technical fixes.

**Recommended fixes, by impact:**
- Add a meta description (120-160 characters) summarizing the page — currently missing entirely, \
so search engines are auto-generating snippets instead of using your framing.
- Add alt text to the 4 images missing it, describing what each image shows.
- Add Open Graph tags (og:title, og:description, og:image) so shared links on social platforms \
render properly instead of falling back to generic previews.
"""
