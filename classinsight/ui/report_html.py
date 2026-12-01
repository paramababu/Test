"""Renders an AnalysisReport (and live stage progress) as self-contained HTML.

Used by the Gradio front end. Every dynamic string is escaped.
"""

from __future__ import annotations

from html import escape

from classinsight.core.constants import STAGES, Stage
from classinsight.models.assessment import AnalysisReport, Assessment, DimensionResult
from classinsight.ui.components.html_parts import (
    CATEGORY_COLOR,
    badge,
    band_color,
    bullet_list,
    card,
    human_size,
    mmss,
    score_ring,
    stat_grid,
)

STATE_LABEL = {"pending": "Waiting", "running": "In progress", "done": "Done", "skipped": "Skipped", "failed": "Failed"}
EVIDENCE_SOURCE = {
    "transcript": "transcript",
    "frame": "frame",
    "audio_metric": "audio metric",
    "video_metric": "video metric",
    "teaching_signal": "transcript signal",
}


def stages_html(states: dict[Stage, tuple[str, str]], title: str = "Analysing the recording") -> str:
    rows = []
    for stage in STAGES:
        state, detail = states.get(stage, ("pending", ""))
        rows.append(
            f"<div class='ci-stage'><span class='ci-dot {state}'></span>"
            f"<span class='name'>{escape(stage.value)}</span>"
            f"<span class='ci-small'>{STATE_LABEL[state]}{' · ' + escape(detail) if detail else ''}</span></div>"
        )
    return f"<div class='ci-card'><h3>{escape(title)}</h3>{''.join(rows)}</div>"


def error_html(message: str) -> str:
    return (
        "<div class='ci-note' style='border-color:#b42318;background:#fef3f2'>"
        f"<b>Analysis failed.</b> {escape(message)}</div>"
    )


def _evidence(d: DimensionResult) -> str:
    rows = []
    for e in d.evidence:
        tag = "obs" if e.basis == "observed" else "inf"
        quote = ""
        if e.quote:
            note = " (quote not found verbatim)" if e.quote_verified is False else ""
            quote = f"<div class='ci-quote'>“{escape(e.quote)}”{note}</div>"
        rows.append(
            f"<div class='ci-ev'><span class='ci-ts'>{mmss(e.timestamp_s)}</span><div>"
            f"<span class='ci-tag {tag}'>{e.basis}</span>"
            f"<span class='ci-tag'>{EVIDENCE_SOURCE[e.evidence_type]} · {escape(e.source_id)}</span>"
            f"{escape(e.observation)}{quote}</div></div>"
        )
    return "".join(rows)


def _dimension(d: DimensionResult, thresholds: dict[str, float]) -> str:
    if d.assessed:
        color = band_color(d.score, thresholds)
        bar = f"<div class='ci-bar'><span style='width:{d.score}%;background:{color}'></span></div>"
        score = f"{d.score}/100"
        meta = f"weight {d.weight:.0%} · confidence {d.confidence:.0%}"
    else:
        bar, score, meta = "<div class='ci-bar'></div>", "Not assessed", f"weight {d.weight:.0%} · excluded from score"
    details = (
        "<div class='ci-cols'>"
        f"<div><b>Strengths</b>{bullet_list(d.strengths)}</div>"
        f"<div><b>Improvements</b>{bullet_list(d.improvements)}</div></div>"
    )
    if d.evidence:
        details += f"<b>Evidence</b>{_evidence(d)}"
    if d.limitations:
        details += f"<b>Limitations</b>{bullet_list(d.limitations)}"
    return (
        f"<div class='ci-dim'><div class='ci-dim-head'><span class='ci-dim-name'>{escape(d.label)}</span>"
        f"<span class='ci-dim-score'>{score}</span></div>{bar}<div class='ci-small'>{meta}</div>"
        f"<p style='margin:.35rem 0 .3rem 0'>{escape(d.summary)}</p>"
        f"<details><summary>Evidence &amp; details</summary>{details}</details></div>"
    )


def _assessment(a: Assessment, thresholds: dict[str, float]) -> str:
    verdict = (
        f"<div class='ci-card'><div class='ci-verdict'>{score_ring(a.overall_score, a.category)}"
        f"<div class='ci-summary'>{badge(a.category)}"
        f"<span class='ci-small'>&nbsp; confidence {a.confidence:.0%} · rubric coverage "
        f"{a.evidence_coverage:.0%} · {escape(a.provider)} {escape(a.model)}</span>"
        f"<p>{escape(a.summary)}</p></div></div></div>"
    )
    sw = (
        "<div class='ci-cols'>"
        + card("What went well", bullet_list(a.strengths))
        + card("Improvement opportunities", bullet_list(a.improvements))
        + "</div>"
    )
    dims = "".join(_dimension(d, thresholds) for d in a.dimensions)
    t = thresholds
    method = (
        "<p class='ci-small'>Overall score = weighted mean of the dimensions that could be assessed (weights "
        f"renormalised). Categories: Excellent ≥ {t['Excellent']:g}, Good ≥ {t['Good']:g}, "
        f"Average ≥ {t['Average']:g}, otherwise Poor. ‘Observed’ evidence is directly in the cited source; "
        "‘inferred’ is an interpretation.</p>"
    )
    limits = ""
    if a.unknowns or a.limitations:
        limits = (
            "<div class='ci-cols'>"
            + card("Could not be determined", bullet_list(a.unknowns))
            + card("Limitations", bullet_list(a.limitations))
            + "</div>"
        )
    return verdict + sw + card("Dimension breakdown", dims + method) + limits


def report_html(report: AnalysisReport, thresholds: dict[str, float]) -> str:
    m = report.metadata
    head = (
        "<div class='ci-hero'><div class='ci-kicker'>ClassInsight AI · Assessment report</div>"
        f"<h1>{escape(report.filename)}</h1>"
        f"<p>{mmss(m.duration_s)} · {escape(m.resolution)} · {human_size(m.file_size_bytes)} · "
        f"analysed in {report.processing_seconds:.0f}s</p></div>"
    )
    a = report.assessment
    if a is None:
        body = (
            f"<div class='ci-note'><b>No quality rating was produced.</b> {escape(report.ai_status)} "
            "The technical analysis below is based on the actual recording.</div>"
        )
    else:
        body = _assessment(a, thresholds)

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
    notes = au.notes + vi.notes + te.notes + ([] if a else report.limitations)
    tech = card("Technical quality", stat_grid(items) + (bullet_list(notes) if notes else ""))

    frames = ""
    if report.key_frames:
        figs = "".join(
            f"<figure><img src='data:image/jpeg;base64,{k.image_b64}' alt='frame {escape(k.id)}'/>"
            f"<figcaption>{escape(k.id)} · {mmss(k.timestamp_s)}</figcaption></figure>"
            for k in report.key_frames
        )
        frames = card("Key frames reviewed (faces blurred)", f"<div class='ci-frames'>{figs}</div>")

    if report.transcript.available:
        lines = "\n".join(
            f"[{s.id} {mmss(s.start_s)}] {s.speaker_guess:>7}: {s.text}" for s in report.transcript.segments
        )
        tr = f"<pre class='ci-pre'>{escape(lines)}</pre>"
    else:
        tr = f"<p>{escape(report.transcript.limitation or 'No transcript available.')}</p>"
    transcript = card(
        "Transcript",
        f"<details><summary>Show transcript (machine-generated; speaker labels are a pitch-based guess)"
        f"</summary>{tr}</details>",
    )
    return f"<div class='ci-root'>{head}{body}{tech}{frames}{transcript}</div>"


__all__ = ["CATEGORY_COLOR", "error_html", "report_html", "stages_html"]
