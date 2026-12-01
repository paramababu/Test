"""Screen 3 - assessment results."""

from __future__ import annotations

import json
from html import escape

import streamlit as st

from classinsight.config.settings import get_settings
from classinsight.models.assessment import AnalysisReport, Assessment, DimensionResult
from classinsight.ui.components.widgets import (
    CATEGORY_COLOR,
    badge,
    band_color,
    bullet_list,
    card,
    html,
    human_size,
    mmss,
    score_ring,
    stat_grid,
)


def _verdict(a: Assessment) -> str:
    return (
        f"<div class='ci-card'><div class='ci-verdict'>{score_ring(a.overall_score, a.category)}"
        f"<div class='ci-summary'>{badge(a.category)}"
        f"<span class='ci-small'>&nbsp; confidence {a.confidence:.0%} · rubric coverage "
        f"{a.evidence_coverage:.0%} · {escape(a.provider)} {escape(a.model)}</span>"
        f"<p>{escape(a.summary)}</p></div></div></div>"
    )


def _evidence_html(d: DimensionResult) -> str:
    if not d.evidence:
        return ""
    rows = []
    for e in d.evidence:
        tag = "obs" if e.basis == "observed" else "inf"
        src = {
            "transcript": "transcript",
            "frame": "frame",
            "audio_metric": "audio metric",
            "video_metric": "video metric",
            "teaching_signal": "transcript signal",
        }[e.evidence_type]
        quote = (
            (
                f"<div class='ci-quote'>“{escape(e.quote)}”"
                f"{'' if e.quote_verified is not False else ' (quote not found verbatim)'}</div>"
            )
            if e.quote
            else ""
        )
        rows.append(
            f"<div class='ci-ev'><span class='ci-ts'>{mmss(e.timestamp_s)}</span><div>"
            f"<span class='ci-tag {tag}'>{e.basis}</span>"
            f"<span class='ci-tag'>{src} · {escape(e.source_id)}</span>"
            f"{escape(e.observation)}{quote}</div></div>"
        )
    return "".join(rows)


def _dimension(d: DimensionResult) -> None:
    color = band_color(d.score, get_settings().category_thresholds) if d.assessed else CATEGORY_COLOR["Poor"]
    score_txt = f"{d.score}/100" if d.assessed else "Not assessed"
    bar = (
        f"<div class='ci-bar'><span style='width:{d.score}%;background:{color}'></span></div>"
        if d.assessed
        else "<div class='ci-bar'></div>"
    )
    html(
        f"<div class='ci-dim'><div class='ci-dim-head'><span class='ci-dim-name'>{escape(d.label)}</span>"
        f"<span class='ci-dim-score'>{score_txt}</span></div>{bar}"
        f"<div class='ci-small'>weight {d.weight:.0%}"
        f"{f' · confidence {d.confidence:.0%}' if d.assessed else ''}</div>"
        f"<p style='margin:.35rem 0 0 0'>{escape(d.summary)}</p></div>"
    )
    with st.expander(f"Evidence & details — {d.label}", expanded=False):
        c1, c2 = st.columns(2)
        c1.markdown("**Strengths**")
        c1.markdown(bullet_list(d.strengths), unsafe_allow_html=True)
        c2.markdown("**Improvements**")
        c2.markdown(bullet_list(d.improvements), unsafe_allow_html=True)
        ev = _evidence_html(d)
        if ev:
            st.markdown("**Evidence**")
            html(ev)
        if d.limitations:
            st.markdown("**Limitations**")
            html(bullet_list(d.limitations))


def render(report: AnalysisReport) -> None:
    m = report.metadata
    html(
        "<div class='ci-hero'><div class='ci-kicker'>ClassInsight AI · Assessment report</div>"
        f"<h1>{escape(report.filename)}</h1>"
        f"<p>{mmss(m.duration_s)} · {m.resolution} · {human_size(m.file_size_bytes)} · "
        f"analysed in {report.processing_seconds:.0f}s</p></div>"
    )

    a = report.assessment
    if a is None:
        html(
            f"<div class='ci-note'><b>No quality rating was produced.</b> {escape(report.ai_status)} "
            "The technical analysis below is based on the actual recording.</div>"
        )
    else:
        html(_verdict(a))
        c1, c2 = st.columns(2)
        with c1:
            html(card("What went well", bullet_list(a.strengths)))
        with c2:
            html(card("Improvement opportunities", bullet_list(a.improvements)))
        st.markdown("#### Dimension breakdown")
        with st.container(border=True):
            for d in a.dimensions:
                _dimension(d)
        t = get_settings().category_thresholds
        st.caption(
            "Overall score = weighted mean of the dimensions that could be assessed (weights renormalised); "
            f"category thresholds: Excellent ≥ {t['Excellent']:g}, Good ≥ {t['Good']:g}, "
            f"Average ≥ {t['Average']:g}, otherwise Poor. "
            "'Observed' evidence is directly in the cited source; 'inferred' is an interpretation."
        )
        if a.unknowns or a.limitations:
            c1, c2 = st.columns(2)
            with c1:
                html(card("Could not be determined", bullet_list(a.unknowns)))
            with c2:
                html(card("Limitations", bullet_list(a.limitations)))

    st.markdown("#### Technical quality")
    au, vi, te = report.audio, report.visual, report.teaching
    items = [
        ("Audio clarity", au.clarity if au.available else "no audio"),
        ("Signal-to-noise", f"{au.snr_db:.0f} dB" if au.available else "—"),
        ("Speech activity", f"{au.speech_activity_ratio:.0%}" if au.available else "—"),
        ("Pauses ≥ 8 s", str(au.long_pause_count) if au.available else "—"),
        ("Longest pause", f"{au.longest_pause_s:.0f} s" if au.available else "—"),
        ("Volume variation", f"{au.loudness_std_db:.1f} dB" if au.available else "—"),
        ("Content on screen", f"{vi.content_on_screen_ratio:.0%}" if vi.available else "—"),
        ("Camera feed visible", f"{vi.camera_face_ratio:.0%}" if vi.available else "—"),
        ("Longest static screen", mmss(vi.longest_static_s) if vi.available else "—"),
        ("Teacher questions", f"{te.teacher_questions} ({te.teacher_questions_per_10min}/10 min)"),
        ("Second-voice talk share", f"{te.other_voice_talk_ratio:.0%}"),
        ("Speaking rate", f"{te.teacher_words_per_min:.0f} wpm" if te.teacher_words_per_min else "—"),
    ]
    html(stat_grid(items))
    notes = au.notes + vi.notes + te.notes + ([] if a else report.limitations)
    if notes:
        html("<div style='margin-top:.75rem'>" + bullet_list(notes) + "</div>")

    if report.key_frames:
        st.markdown("#### Key frames reviewed (faces blurred)")
        figs = "".join(
            f"<figure><img src='data:image/jpeg;base64,{k.image_b64}' alt='frame {escape(k.id)}'/>"
            f"<figcaption>{escape(k.id)} · {mmss(k.timestamp_s)}</figcaption></figure>"
            for k in report.key_frames
        )
        html(f"<div class='ci-frames'>{figs}</div>")

    with st.expander("Transcript (machine-generated; speaker labels are a pitch-based guess)"):
        if report.transcript.available:
            st.text(
                "\n".join(
                    f"[{s.id} {mmss(s.start_s)}] {s.speaker_guess:>7}: {s.text}" for s in report.transcript.segments
                )
            )
        else:
            st.write(report.transcript.limitation or "No transcript available.")

    c1, c2 = st.columns([1, 1])
    c1.download_button(
        "Download report (JSON)",
        file_name="classinsight_report.json",
        mime="application/json",
        data=json.dumps(report.model_dump(exclude={"key_frames"}), indent=2, default=str),
    )
    if c2.button("Analyze another recording", type="primary"):
        st.session_state.pop("report", None)
        st.session_state["view"] = "upload"
        st.rerun()
