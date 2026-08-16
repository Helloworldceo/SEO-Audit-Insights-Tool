"""SEO Audit & Insights Tool — Streamlit app.

Crawls a URL (optionally a few internal links deep), scores it against a
from-scratch weighted SEO rubric, and drafts prioritized fix recommendations
via an LLM.
"""

import os
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent / "src"))

from crawler import crawl, check_sitemap_common_location  # noqa: E402
from analyzer import analyze_page  # noqa: E402
from scoring import score_page, PageScoreCard  # noqa: E402
from llm_recommend import generate_recommendations, FALLBACK_EXAMPLE  # noqa: E402

load_dotenv()

st.set_page_config(page_title="SEO Audit & Insights Tool", page_icon="🔍", layout="wide")


def grade_for(pct: float) -> tuple[str, str]:
    if pct >= 90:
        return "A", "#1a9e5c"
    if pct >= 75:
        return "B", "#2e74b5"
    if pct >= 60:
        return "C", "#c9a227"
    if pct >= 40:
        return "D", "#d2691e"
    return "F", "#c0392b"


def render_scorecard(scorecard: PageScoreCard, chart_key: str):
    grade, color = grade_for(scorecard.percentage)
    c1, c2 = st.columns([1, 3])
    with c1:
        st.markdown(
            f"<div style='text-align:center;padding:1.2rem;border-radius:12px;"
            f"border:1px solid #33333330;'>"
            f"<div style='font-size:2.6rem;font-weight:800;color:{color};'>{grade}</div>"
            f"<div style='font-size:1.1rem;'>{scorecard.percentage}%</div>"
            f"<div style='font-size:0.8rem;color:#888;'>{scorecard.total_score}/{scorecard.total_max} pts</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with c2:
        cats = sorted(scorecard.categories, key=lambda c: c.score / c.max_score)
        fig = go.Figure(go.Bar(
            x=[c.score / c.max_score * 100 for c in cats],
            y=[c.name for c in cats],
            orientation="h",
            marker_color=["#c0392b" if c.score / c.max_score < 0.5 else "#2e74b5" for c in cats],
            text=[f"{c.score}/{c.max_score}" for c in cats],
            textposition="outside",
        ))
        fig.update_layout(
            height=340, margin=dict(l=10, r=40, t=10, b=10),
            xaxis=dict(range=[0, 105], title="% of category earned"),
            template="plotly_white",
        )
        st.plotly_chart(fig, width="stretch", key=f"chart_{chart_key}")

    with st.expander("Full category detail"):
        for cat in scorecard.categories:
            st.markdown(f"**{cat.name}** — {cat.score}/{cat.max_score}  \n{cat.note}")


def main():
    st.title("🔍 SEO Audit & Insights Tool")
    st.caption(
        "Crawls a page (optionally a few internal links deep), scores it against a from-scratch "
        "weighted SEO rubric — no third-party audit API — and drafts prioritized fix recommendations."
    )

    with st.sidebar:
        st.header("Audit settings")
        url = st.text_input("URL to audit", placeholder="example.com or https://example.com")
        shallow_crawl = st.checkbox("Also crawl a few internal links", value=False)
        max_pages = st.slider("Max pages (if crawling)", 2, 15, 5) if shallow_crawl else 1
        run = st.button("Run audit", type="primary")

    # Only the exact rerun triggered by clicking "Run audit" has run==True — any
    # later interaction (e.g. a "Generate recommendations" button inside a tab)
    # reruns the script with run==False. Results are cached in session_state so
    # they survive those later reruns instead of disappearing.
    if run:
        if not url.strip():
            st.error("Please enter a URL.")
            return
        with st.spinner("Fetching and analyzing..."):
            pages, robots = crawl(url, shallow_crawl=shallow_crawl, max_pages=max_pages)
            sitemap_found = check_sitemap_common_location(url if url.startswith("http") else f"https://{url}")

        scorecards = []
        warnings = []
        for page in pages:
            if page.error:
                warnings.append(f"Could not fetch `{page.url}`: {page.error}")
                continue
            analysis = analyze_page(page.url, page.html)
            scorecards.append((page, score_page(analysis, robots, sitemap_found)))

        st.session_state["audit_result"] = {"scorecards": scorecards, "warnings": warnings}

    result = st.session_state.get("audit_result")
    if result is None:
        st.info("Enter a URL in the sidebar and click **Run audit** to get started. Try your own site!")
        return

    for w in result["warnings"]:
        st.warning(w)

    scorecards = result["scorecards"]
    if not scorecards:
        st.error("No pages could be audited — the site may be blocking automated requests or unreachable.")
        return

    if len(scorecards) > 1:
        avg_pct = round(sum(sc.percentage for _, sc in scorecards) / len(scorecards), 1)
        st.subheader(f"Site overview — {len(scorecards)} pages audited, average score {avg_pct}%")
        for page, sc in scorecards:
            st.write(f"- `{page.url}` — **{sc.percentage}%** ({sc.total_score}/{sc.total_max}), fetched in {page.fetch_ms:.0f}ms")
        st.divider()

    tab_labels = [f"{p.url.split('//')[-1][:40]}" for p, _ in scorecards]
    tabs = st.tabs(tab_labels)
    for tab, (page, scorecard) in zip(tabs, scorecards):
        with tab:
            render_scorecard(scorecard, chart_key=page.url)

            st.subheader("AI-drafted recommendations")
            if st.button("Generate recommendations", key=f"rec_{page.url}"):
                if not os.environ.get("DEEPSEEK_API_KEY"):
                    st.warning("`DEEPSEEK_API_KEY` is not set — showing an example of the intended output instead.")
                    st.markdown(FALLBACK_EXAMPLE)
                else:
                    with st.spinner("Drafting recommendations..."):
                        try:
                            st.markdown(generate_recommendations(scorecard))
                        except Exception as e:
                            st.error(f"Could not generate recommendations: {e}")


if __name__ == "__main__":
    main()
