"""ClassInsight AI - Streamlit entry point (routing between upload, processing and results)."""

from __future__ import annotations

import streamlit as st

from classinsight.ai.provider_factory import provider_status
from classinsight.config.settings import get_settings
from classinsight.ui import processing_page, results_page, upload_page
from classinsight.ui.components.widgets import inject_css


def main() -> None:
    st.set_page_config(page_title="ClassInsight AI", page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
    inject_css()
    settings = get_settings()

    with st.sidebar:
        st.markdown("### ClassInsight AI")
        _, status = provider_status(settings)
        st.markdown(f"**AI provider:** {status}")
        st.markdown(f"**Transcription:** {settings.transcription_provider} ({settings.whisper_model})")
        st.markdown(
            f"**Frames to AI:** {settings.max_frames_to_ai if settings.send_frames_to_llm else 0}, faces "
            f"{'blurred' if settings.blur_faces else 'not blurred'}"
        )
        st.caption("Recordings are processed in a private temp folder and deleted after analysis.")

    # One shared slot so the previous view's widgets never linger (greyed out) under the next one.
    page = st.empty().container()
    view = st.session_state.get("view", "upload")
    with page:
        if view == "processing":
            processing_page.render(settings)
        elif view == "results" and st.session_state.get("report") is not None:
            results_page.render(st.session_state["report"])
        else:
            upload_page.render(settings)


if __name__ == "__main__":
    main()
