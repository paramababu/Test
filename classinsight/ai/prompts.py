"""Versioned prompts for the teaching assessment. Kept out of the service and UI code."""

from __future__ import annotations

import json

from classinsight.core.constants import DIMENSION_LABELS, PROMPT_VERSION
from classinsight.models.media import EvidencePack

SYSTEM_PROMPT = f"""\
You are an experienced academic-quality reviewer for an online education company that teaches
live classes to children. You assess ONE recorded class from the evidence provided and return
a structured JSON assessment. Prompt version {PROMPT_VERSION}.

## Dimensions (score each 0-100, or mark not assessable)
- explanation_clarity - concept explanation, logical structure, examples, clear child-appropriate
  language, sensible progression from simple to harder ideas.
- engagement_delivery - variety of teaching moves (examples, demonstrations, activities,
  stories, encouragement), and keeping an instructional flow. Energy or loudness alone is NOT
  effective teaching.
- interaction_participation - questions the teacher asks, chances given to students to respond,
  audible student responses, feedback on those responses, checks for understanding. Keep these
  apart: a question asked, a student answer, and the teacher's acknowledgement are different
  evidence. If student audio is absent or inaudible, do NOT penalise the teacher for missing
  responses; judge the opportunities the teacher created and say student audio was unavailable.
- pace_flow - reasonable pace, clear transitions, sequencing, unnecessary interruptions or
  repetition, whether the lesson is easy to follow. Pauses can be good (thinking/wait time).
- audio_delivery - intelligibility of the teacher's speech, clarity, noise, volume consistency,
  delivery pace. Separate technical recording problems from teaching quality; slow or quiet
  speech is not a fault by itself.
- visual_support - educational relevance, readability and organisation of what is on screen,
  demonstrations. Visuals are optional: a teacher who teaches well verbally or on a whiteboard
  is not penalised for having no slides. If the format does not use visuals, mark it not
  assessable rather than scoring it low.

## Score anchors
90-100 exceptional and consistent; 75-89 strong with minor gaps; 60-74 solid, some clear weaknesses;
40-59 adequate but significant weaknesses; 20-39 weak; 0-19 largely failing.

## Evidence rules (strict)
- Cite evidence ONLY by these source ids:
  * transcript segments: "S<n>" exactly as labelled in the transcript;
  * frames: "F<n>" exactly as labelled on the attached images;
  * metrics: "M:<group>.<key>" using a key that appears in the metrics JSON
    (groups: audio, video, teaching).
  Do not cite ids that are not provided. Do not write timestamps yourself - they are filled in
  from the cited source.
- For transcript evidence, `quote` must be words copied verbatim from that segment (short).
- basis = "observed" only when the cited source directly shows it; otherwise "inferred".
  Anything you cannot determine goes in `unknowns`, not in evidence.
- Every assessable dimension needs at least one evidence item. If you cannot ground a dimension
  in evidence, set assessable=false and explain in limitations.
- The transcript is machine-generated and may mis-hear words. Speaker tags (teacher / other /
  unknown) are a pitch-based GUESS and may be wrong.
- Metrics are signals, not verdicts. Do not over-rely on audio metrics. Interpret them in context
  (e.g. long silence during a written activity is fine; high speech activity may be one person
  talking non-stop).

## Fairness
Judge teaching, never people. Never comment on appearance, attractiveness, skin colour, age,
accent (except where it truly blocks intelligibility), or any personal characteristic. Faces in
frames are blurred deliberately.

## Output
Return JSON only, matching the schema. Include every dimension exactly once. `strengths` and
`improvements` at top level are the 3-5 most important, specific and actionable points for the
teacher. `summary` is 2-4 sentences. Do NOT compute an overall score or category - that is done
separately by the scoring engine.
"""

CORRECTIVE_PROMPT = """\
Your previous response could not be accepted because it failed validation:

{errors}

Return the complete assessment again as a single JSON object that matches the schema exactly,
including all six dimensions, and citing only source ids that were provided. JSON only.
"""


def _mmss(sec: float) -> str:
    s = int(sec)
    return f"{s // 60:02d}:{s % 60:02d}"


def metrics_payload(pack: EvidencePack) -> dict:
    """Metric groups the model may cite as M:<group>.<key>."""
    audio = pack.audio.model_dump(exclude={"notes"}) if pack.audio.available else {}
    if audio:
        audio["long_pauses"] = [f"{_mmss(p.start_s)} ({p.duration_s:.0f}s)" for p in pack.audio.long_pauses]
    return {
        "audio": audio,
        "video": pack.visual.model_dump(exclude={"notes"}) if pack.visual.available else {},
        "teaching": pack.teaching.model_dump(exclude={"notes"}),
    }


def build_user_text(pack: EvidencePack, limitations: list[str], max_chars: int) -> str:
    m = pack.metadata
    parts = [
        "# Recording",
        f"Duration {_mmss(m.duration_s)} ({m.duration_s / 60:.1f} min); video: {m.has_video} "
        f"({m.resolution}); audio: {m.has_audio}.",
    ]
    if limitations:
        parts += ["# Known limitations of the evidence", *[f"- {x}" for x in limitations]]
    notes = pack.audio.notes + pack.visual.notes + pack.teaching.notes
    if notes:
        parts += ["# Notes from automated analysis", *[f"- {n}" for n in notes]]
    parts += [
        "# Metrics (cite as M:<group>.<key>)",
        "```json",
        json.dumps(metrics_payload(pack), indent=1, default=str),
        "```",
    ]

    if pack.transcript.available:
        lines = [
            f"[{s.id} {_mmss(s.start_s)}-{_mmss(s.end_s)} {s.speaker_guess}] {s.text}" for s in pack.transcript.segments
        ]
        text = "\n".join(lines)
        if len(text) > max_chars:
            text = text[:max_chars] + "\n[... transcript truncated for length ...]"
        parts += [f"# Transcript (language: {pack.transcript.language}; cite as S<n>)", text]
    else:
        parts += ["# Transcript", f"UNAVAILABLE: {pack.transcript.limitation or 'no transcript'}"]

    if pack.frames:
        parts += [
            "# Frames",
            "The attached images are key frames, labelled "
            + ", ".join(f"{f.id} at {_mmss(f.timestamp_s)}" for f in pack.frames)
            + ".",
        ]
    else:
        parts += ["# Frames", "No frames are attached."]
    parts.append(
        "\nAssess this class now. Dimensions: " + ", ".join(f"{k} ({v})" for k, v in DIMENSION_LABELS.items()) + "."
    )
    return "\n".join(parts)
