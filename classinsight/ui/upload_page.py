"""Screen 1 - landing and upload."""

from __future__ import annotations

import streamlit as st

from classinsight.ai.provider_factory import provider_status
from classinsight.config.settings import Settings
from classinsight.ui.components.widgets import html


def render(settings: Settings) -> None:
    html(
        "<div class='ci-hero'><div class='ci-kicker'>Humaniti AI · Class quality intelligence</div>"
        "<h1>ClassInsight AI</h1>"
        "<p>Upload a recording of an online class. ClassInsight listens to the lesson, reads the screen, "
        "and rates it <b>Poor</b>, <b>Average</b>, <b>Good</b> or <b>Excellent</b>. Every finding is "
        "linked to a moment in the recording.</p></div>"
    )

    ready, status = provider_status(settings)
    if not ready:
        html(
            f"<div class='ci-note'><b>AI assessment is not configured</b> — {status} The technical analysis "
            "(audio, transcript, screen) will still run, but no quality rating will be given.</div>"
        )

    exts = ", ".join(e.lstrip(".").upper() for e in settings.allowed_extensions)
    uploaded = st.file_uploader(
        "Class recording",
        type=[e.lstrip(".") for e in settings.allowed_extensions],
        help=f"{exts} · up to {settings.max_upload_mb} MB · up to {settings.max_duration_s // 60} minutes",
    )
    st.caption(
        f"Supported: {exts} (MP4 recommended) · max {settings.max_upload_mb} MB · "
        f"max {settings.max_duration_s // 60} min · the recording must have an audio track for a full assessment."
    )

    url = None
    if settings.allow_url_input:
        url = st.text_input("…or a direct link to the video (http/https)", placeholder="https://")

    use_ai = st.toggle(
        "Run AI assessment", value=ready, disabled=not ready, help="Turn off to run only the local technical analysis."
    )
    if st.button("Analyze class", type="primary", disabled=not (uploaded or url)):
        job = {"upload": uploaded, "url": url if not uploaded else None, "use_ai": use_ai}
        st.session_state["job"] = job
        st.session_state["view"] = "processing"
        st.rerun()

    with st.expander("What happens to the recording?"):
        st.markdown(
            "- The file is stored in a private temporary folder and **deleted as soon as the analysis ends** "
            "(also if it fails).\n"
            "- Speech is transcribed **on this server** (faster-whisper); audio never leaves it.\n"
            "- If AI assessment is on, the **transcript, numeric metrics and up to "
            f"{settings.max_frames_to_ai} key frames with faces blurred** are sent to the configured AI "
            f"provider ({status}). Nothing else is sent.\n"
            "- Transcripts are never written to logs."
        )
