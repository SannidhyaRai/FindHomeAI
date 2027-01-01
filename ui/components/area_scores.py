"""Shows how an area's score is made up."""

from collections.abc import Sequence

import streamlit as st

from utils.area_scores import AreaScore
from utils.formatters import NOT_AVAILABLE

_HOW = (
    "Scores count places near the middle of the area. They don't judge quality, traffic or "
    "travel time."
)


def format_score(score: float | None) -> str:
    return NOT_AVAILABLE if score is None else f"{score:.1f} out of 10"


def render_area_breakdown(result: AreaScore, homes: Sequence[str] = ()) -> None:
    """One area: a bar for each category, with the reasons. homes are the ones asked about."""
    around = f" (around {', '.join(homes)})" if homes else ""
    title = f"{result.area}{around}: {format_score(result.overall)}"
    missing: dict[tuple[str, ...], list[str]] = {}  # Categories without a score, by reason
    with st.expander(title), st.container(gap="xxsmall"):
        for category in result.categories:
            if category.score is None:
                missing.setdefault(category.reasons, []).append(category.name)
                continue
            st.progress(
                category.score / 10, text=f"**{category.name}:** {format_score(category.score)}"
            )
            st.caption(" · ".join(category.reasons))
        for reasons, names in missing.items():
            st.markdown(f":small[**{' and '.join(names)}:** {NOT_AVAILABLE}]")
            st.caption(" · ".join(reasons))
        st.caption(f"{_HOW} The overall score leaves out anything that isn't available.")


def render_area_table(results: Sequence[AreaScore]) -> None:
    """Several areas side by side, in the order given."""
    with st.expander(f"Scores for all {len(results)} areas compared"):
        scored = [
            category.name
            for position, category in enumerate(results[0].categories)
            if any(result.categories[position].score is not None for result in results)
        ]
        missing = [c.name for c in results[0].categories if c.name not in scored]
        rows = [
            {"Area": result.area, "Overall": result.overall}
            | {c.name: c.score for c in result.categories if c.name in scored}
            for result in results
        ]
        numbers = {
            name: st.column_config.NumberColumn(format="%.1f") for name in ("Overall", *scored)
        }
        st.dataframe(rows, hide_index=True, column_config=numbers)
        if missing:
            st.caption(f"{' and '.join(missing)}: {NOT_AVAILABLE} for these areas.")
        st.caption(_HOW)
