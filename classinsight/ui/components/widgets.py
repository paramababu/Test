"""Streamlit helpers plus re-exports of the shared HTML building blocks."""

from __future__ import annotations

import streamlit as st

from classinsight.ui.components.html_parts import (  # noqa: F401 - re-exported for the Streamlit pages
    CATEGORY_COLOR,
    badge,
    band_color,
    bullet_list,
    card,
    human_size,
    mmss,
    score_ring,
    stat_grid,
    theme_css,
)


def inject_css() -> None:
    st.markdown(f"<style>{theme_css()}</style>", unsafe_allow_html=True)


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)
