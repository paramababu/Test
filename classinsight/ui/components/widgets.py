"""Small HTML building blocks. Every piece of dynamic text is escaped."""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

CATEGORY_COLOR = {"Excellent": "#067647", "Good": "#1d4ed8", "Average": "#b54708", "Poor": "#b42318"}
_CSS = Path(__file__).resolve().parent.parent / "styles" / "theme.css"


def inject_css() -> None:
    st.markdown(f"<style>{_CSS.read_text()}</style>", unsafe_allow_html=True)


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def mmss(sec: float | None) -> str:
    if sec is None:
        return "—"
    s = int(sec)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"  # pragma: no cover


def stat_grid(items: list[tuple[str, str]]) -> str:
    cells = "".join(
        f"<div class='ci-stat'><div class='k'>{escape(k)}</div><div class='v'>{escape(v)}</div></div>" for k, v in items
    )
    return f"<div class='ci-grid'>{cells}</div>"


def card(title: str, body: str) -> str:
    return f"<div class='ci-card'><h3>{escape(title)}</h3>{body}</div>"


def bullet_list(items: list[str]) -> str:
    if not items:
        return "<p class='ci-muted'>None recorded.</p>"
    return "<ul class='ci-list'>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"


def score_ring(score: float, category: str) -> str:
    color = CATEGORY_COLOR.get(category, "#3b5bdb")
    return (
        f"<div class='ci-ring' style='--p:{max(0, min(100, score)):.0f};--c:{color}'>"
        f"<div><div><div class='n'>{score:.1f}</div><div class='d'>out of 100</div></div></div></div>"
    )


def band_color(score: float, thresholds: dict[str, float]) -> str:
    for cat in ("Excellent", "Good", "Average"):
        if score >= thresholds.get(cat, 101):
            return CATEGORY_COLOR[cat]
    return CATEGORY_COLOR["Poor"]


def badge(category: str) -> str:
    return f"<span class='ci-badge ci-{escape(category)}'>{escape(category)}</span>"
