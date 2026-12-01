"""Streamlit front end: upload a class recording (or paste a link) and get a rated assessment."""
from __future__ import annotations

import os
import tempfile

import streamlit as st

from classq import judge, media, pipeline, references

st.set_page_config(page_title="Class Quality Assessor", page_icon="🎓", layout="wide")

BADGE = {"Excellent": "#1a7f37", "Good": "#2f81f7", "Average": "#bf8700", "Poor": "#cf222e"}

st.title("🎓 Class Quality Assessor")
st.caption("Upload a recording of an online class. The app listens to it, looks at the screen, and rates it "
           "**Poor / Average / Good / Excellent** with specific, timestamped observations.")

with st.sidebar:
    st.header("Settings")
    whisper = st.selectbox("Speech-to-text model", ["base", "small", "tiny"], index=0,
                           help="Larger = more accurate transcript, slower. Runs on this server.")
    send_frames = st.checkbox("Send key frames to the AI judge", value=True,
                              help="8 frames from across the class, with detected faces blurred.")
    st.markdown("---")
    refs = references.load()
    st.markdown(f"**Calibration references:** {len(refs)} labelled samples" if refs
                else "**Calibration references:** none loaded")
    st.markdown("**Judge:** " + (f"`{judge.MODEL}`" if os.environ.get("ANTHROPIC_API_KEY")
                                  else "rule-based (set `ANTHROPIC_API_KEY` for the AI judge)"))
    st.markdown("---")
    st.caption("Privacy: audio is transcribed on this server; only the transcript, metrics and "
               "face-blurred frames are sent to the AI judge. Uploaded files are deleted after analysis.")

tab_up, tab_link = st.tabs(["Upload a file", "Paste a link"])
with tab_up:
    up = st.file_uploader("Class recording", type=["mp4", "mkv", "webm", "mov", "avi", "mp3", "m4a", "wav"])
with tab_link:
    link = st.text_input("Direct video URL or Google Drive share link")

go = st.button("Assess class", type="primary", disabled=not (up or link))

if go:
    tmpdir = tempfile.mkdtemp(prefix="classq_in_")
    bar = st.progress(0.0, text="Starting")
    try:
        if up:
            path = os.path.join(tmpdir, "input" + os.path.splitext(up.name)[1])
            with open(path, "wb") as f:
                f.write(up.getbuffer())
        else:
            bar.progress(0.01, text="Downloading")
            path = media.download(link, tmpdir)

        res = pipeline.analyse(path, progress=lambda m, p: bar.progress(p, text=m), whisper_model=whisper)
        bar.progress(0.9, text="AI judge is reviewing the evidence")
        out = judge.assess(res, refs, send_frames=send_frames)
        bar.progress(1.0, text=f"Done in {res['processing_s']:.0f}s of analysis")
        st.session_state["result"] = (res, out)
    except Exception as e:  # show the problem instead of a stack trace
        bar.empty()
        st.error(f"Could not assess this recording: {e}")
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

if "result" in st.session_state:
    res, out = st.session_state["result"]
    colour = BADGE.get(out["rating"], "#555")
    st.markdown(
        f"<div style='padding:18px;border-radius:10px;background:{colour}15;border:2px solid {colour}'>"
        f"<span style='font-size:2rem;font-weight:700;color:{colour}'>{out['rating']}</span>"
        f"&nbsp;&nbsp;<span style='opacity:.75'>confidence: {out.get('confidence', '?')} · "
        f"{out.get('engine', '')}</span><p style='margin-top:8px'>{out['summary']}</p></div>",
        unsafe_allow_html=True)
    st.write("")

    if out.get("dimensions"):
        cols = st.columns(3)
        for i, d in enumerate(out["dimensions"]):
            with cols[i % 3]:
                st.metric(d["name"], f"{d['score']}/5")
                st.caption(d["evidence"])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("✅ What went well")
        for o in out.get("strengths", []):
            st.markdown(f"- **{o['timestamp']}** — {o['observation']}")
    with c2:
        st.subheader("⚠️ What held it back")
        for o in out.get("issues", []):
            st.markdown(f"- **{o['timestamp']}** — {o['observation']}")
    if out.get("recommendations"):
        st.subheader("💡 Suggestions for the teacher")
        for r in out["recommendations"]:
            st.markdown(f"- {r}")
    if out.get("misleading_signals"):
        with st.expander("Signals the judge discounted"):
            st.write(out["misleading_signals"])

    with st.expander("Measured signals"):
        m1, m2, m3 = st.columns(3)
        sp, au, vi = res["speech"], res["audio"], res["visual"]
        m1.metric("Student talk share", f"{sp.get('student_talk_ratio', 0):.0%}" if sp else "–")
        m1.metric("Teacher questions / 10 min", sp.get("teacher_questions_per_10min", "–"))
        m1.metric("Longest teacher monologue", f"{sp.get('longest_teacher_monologue_s', 0)} s" if sp else "–")
        m2.metric("Speech activity", f"{au.get('speech_activity_ratio', 0):.0%}" if au else "–")
        m2.metric("Signal-to-noise", f"{au.get('snr_estimate_db', '–')} dB")
        m2.metric("Longest silence", f"{au.get('longest_silence_s', '–')} s")
        m3.metric("Faces visible", f"{vi.get('face_visible_ratio', 0):.0%}" if vi else "–")
        m3.metric("Teaching content on screen", f"{vi.get('content_on_screen_ratio', 0):.0%}" if vi else "–")
        m3.metric("Static screen", f"{vi.get('static_screen_ratio', 0):.0%}" if vi else "–")
        near = references.nearest(res["features"], refs)
        if near:
            st.caption("Closest labelled samples by metrics: "
                       + ", ".join(f"{n['label']} ({n['distance']})" for n in near))
        st.json({"audio": au, "speech": sp, "visual": vi, "duration_s": res["duration_s"]}, expanded=False)
    with st.expander("Transcript (machine-generated; T = teacher, S = other voice — a pitch-based guess)"):
        st.text(res["transcript_text"] or "(no speech detected)")
