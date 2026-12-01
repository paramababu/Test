"""Screen 2 - processing. Stage states come from the orchestrator as each step really runs."""

from __future__ import annotations

from html import escape

import streamlit as st

from classinsight.config.settings import Settings
from classinsight.core.constants import STAGES, Stage
from classinsight.services.assessment_orchestrator import AssessmentOrchestrator, run_safely
from classinsight.ui.components.widgets import html

LABEL = {"pending": "Waiting", "running": "In progress", "done": "Done", "skipped": "Skipped", "failed": "Failed"}


def _render_stages(slot, states: dict[Stage, tuple[str, str]]) -> None:
    rows = []
    for stage in STAGES:
        state, detail = states.get(stage, ("pending", ""))
        rows.append(
            f"<div class='ci-stage'><span class='ci-dot {state}'></span>"
            f"<span class='name'>{escape(stage.value)}</span>"
            f"<span class='ci-small'>{LABEL[state]}{' · ' + escape(detail) if detail else ''}</span></div>"
        )
    slot.markdown(
        "<div class='ci-card'><h3>Analysing the recording</h3>" + "".join(rows) + "</div>", unsafe_allow_html=True
    )


def render(settings: Settings) -> None:
    job = st.session_state.get("job")
    if not job:
        st.session_state["view"] = "upload"
        st.rerun()
    html(
        "<div class='ci-hero'><div class='ci-kicker'>ClassInsight AI</div><h1>Processing</h1>"
        "<p>Each step below updates as it actually runs. Long classes spend most of their time in "
        "transcription and AI analysis.</p></div>"
    )
    slot = st.empty()
    states: dict[Stage, tuple[str, str]] = {}
    _render_stages(slot, states)

    def on_stage(stage: Stage, state: str, detail: str) -> None:
        states[stage] = (state, detail)
        _render_stages(slot, states)

    orch = AssessmentOrchestrator(settings, use_llm=job["use_ai"])
    with st.spinner("Working…"):
        if job.get("upload") is not None:
            up = job["upload"]
            report, error = run_safely(lambda: orch.run_upload(up, up.name, up.size, up.type, on_stage=on_stage))
        else:
            report, error = run_safely(lambda: orch.run_url(job["url"], on_stage=on_stage))

    st.session_state.pop("job", None)
    if error:
        for stage in STAGES:
            if states.get(stage, ("pending",))[0] == "running":
                states[stage] = ("failed", "")
        _render_stages(slot, states)
        st.error(error)
        if st.button("Try another recording", type="primary"):
            st.session_state["view"] = "upload"
            st.rerun()
        return
    st.session_state["report"] = report
    st.session_state["view"] = "results"
    st.rerun()
