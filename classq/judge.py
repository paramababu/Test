"""Turns the extracted evidence into a rating with Claude, plus a rule-based fallback."""
from __future__ import annotations

import json
import os

from . import references

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
LABELS = ["Poor", "Average", "Good", "Excellent"]

RUBRIC = """\
You are an experienced academic-quality reviewer for 8x8, an online education company that
teaches live classes to children. You will assess ONE recorded class and rate it
Poor, Average, Good or Excellent.

What a great children's online class looks like (weigh these, roughly in this order):
1. Student engagement & participation - students speak, answer, ask, do things; the teacher
   checks understanding, uses names, waits for answers, responds to what students say.
   A class where the teacher monologues to silent screens is weak even if the content is right.
2. Teaching quality - clear explanation, correct content, examples, scaffolding from easy to
   hard, checks for understanding, corrects mistakes kindly, recaps.
3. Structure & pacing - a recognisable opening, body and close; no long dead air; time used well;
   neither rushed nor dragging.
4. Warmth & energy - encouraging, patient, positive tone suitable for children; praise; rapport.
5. Use of the screen - shared slides / whiteboard / activities that support learning; camera on.
6. Delivery quality - audible, low noise, no long freezes, black screens or tech trouble eating
   into class time. Technical problems matter in proportion to how much learning they cost.

Level guide:
- Excellent: highly interactive, students talk often and meaningfully, clear well-structured
  teaching, warm and energetic, visuals used well, few or no technical issues.
- Good: solid clear teaching with real interaction, minor weaknesses (some long teacher-talk
  stretches, a few missed chances to involve students, small tech hiccups).
- Average: content is delivered but interaction is thin or superficial, pacing/structure uneven,
  limited checking of understanding, or noticeable technical/audio issues.
- Poor: little effective teaching - mostly monologue or chaos, students disengaged or absent,
  long silences/dead time, serious audio/video problems, inappropriate tone, or the class
  largely fails to happen.

How to use the evidence:
- The transcript is machine-generated; speaker tags are a pitch-based GUESS (T = teacher,
  S = other voice, usually a student, T? = unknown). Mis-tags and mis-heard words happen.
  Do not over-penalise transcription noise; judge what was clearly happening.
- Metrics are signals, not verdicts. Watch for misleading ones: high "speech activity" can be
  one person talking non-stop; a static screen is fine during a discussion; low face
  visibility can just mean slides are shared; background noise matters only if it hurts
  comprehension; a short recording may be a clip, not a whole class.
- Reference profiles from labelled sample classes (if provided) show typical metric values per
  level. Use them to calibrate, but the content of the class outranks metric similarity.
- Every observation must be specific and checkable: cite timestamps (mm:ss), quote short
  phrases, or cite numbers. No generic statements like "the teacher was engaging".
- If evidence is thin (e.g. no audio), say so and lower your confidence.
"""

_OBS = {
    "type": "object",
    "additionalProperties": False,
    "required": ["timestamp", "observation"],
    "properties": {
        "timestamp": {"type": "string", "description": "mm:ss or mm:ss-mm:ss, or 'overall'"},
        "observation": {"type": "string"},
    },
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["rating", "confidence", "summary", "dimensions", "strengths", "issues",
                 "recommendations", "misleading_signals"],
    "properties": {
        "rating": {"type": "string", "enum": LABELS},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "summary": {"type": "string", "description": "2-4 sentences: the verdict and the main reasons."},
        "dimensions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "score", "evidence"],
                "properties": {
                    "name": {"type": "string", "enum": [
                        "Student engagement & participation", "Teaching quality",
                        "Structure & pacing", "Warmth & energy", "Use of screen & visuals",
                        "Audio/video delivery"]},
                    "score": {"type": "integer", "description": "1 (very weak) to 5 (excellent)"},
                    "evidence": {"type": "string"},
                },
            },
        },
        "strengths": {"type": "array", "items": _OBS},
        "issues": {"type": "array", "items": _OBS},
        "recommendations": {"type": "array", "items": {"type": "string"}},
        "misleading_signals": {"type": "string",
                               "description": "Which automated signals you discounted or treated with care, and why."},
    },
}


def _evidence_text(res: dict, refs: list[dict]) -> str:
    ev = {
        "duration_min": round(res["duration_s"] / 60, 1),
        "audio_signal": res["audio"],
        "speech_and_interaction": res["speech"],
        "screen": res["visual"],
        "screen_timeline": res["screen_timeline"],
        "rule_based_baseline": heuristic(res)["rating"],
    }
    parts = ["## Automated measurements\n```json\n" + json.dumps(ev, indent=1) + "\n```"]
    if refs:
        parts.append("## Reference profiles (median metrics of labelled sample classes)\n```json\n"
                     + json.dumps(references.label_profiles(refs), indent=1) + "\n```")
        near = references.nearest(res["features"], refs)
        if near:
            parts.append("Closest labelled samples by metrics: " + ", ".join(
                f"{n['label']} (distance {n['distance']})" for n in near))
    parts.append("## Transcript (mm:ss, speaker guess: text)\n" + (res["transcript_text"] or "(no speech detected)"))
    if res["key_frames"]:
        parts.append(f"## Key frames\n{len(res['key_frames'])} frames sampled across the class are attached "
                     "above (faces blurred for privacy); each is labelled with its timestamp.")
    return "\n\n".join(parts)


def assess(res: dict, refs: list[dict] | None = None, send_frames: bool = True) -> dict:
    """Rate a class with Claude. Falls back to the rule-based assessment without an API key."""
    refs = references.load() if refs is None else refs
    if not os.environ.get("ANTHROPIC_API_KEY"):
        out = heuristic(res)
        out["engine"] = "rule-based (no ANTHROPIC_API_KEY set)"
        return out

    import anthropic

    content: list[dict] = []
    if send_frames:
        for t, b64 in res["key_frames"]:
            content.append({"type": "text", "text": f"Frame at {int(t)//60:02d}:{int(t)%60:02d}"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
    content.append({"type": "text", "text": _evidence_text(res, refs)
                    + "\n\nAssess this class now. Return the JSON assessment."})

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=32000,
        system=RUBRIC,
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        out = heuristic(res)
        out["engine"] = "rule-based (model declined the request)"
        return out
    text = "".join(b.text for b in msg.content if b.type == "text")
    out = json.loads(text)
    out["engine"] = f"Claude ({msg.model})"
    return out


# ---------------------------------------------------------------- rule-based fallback

def heuristic(res: dict) -> dict:
    """Transparent points-based score from the metrics alone. Used as a baseline signal
    for the model and as a fallback when no API key is configured."""
    a, s, v = res.get("audio", {}), res.get("speech", {}), res.get("visual", {})
    score, strengths, issues = 50.0, [], []

    def add(pts, good, text):
        nonlocal score
        score += pts
        (strengths if good else issues).append({"timestamp": "overall", "observation": text})

    st = s.get("student_talk_ratio")
    if st is not None:
        if st >= 0.25:
            add(15, True, f"Students account for ~{st:.0%} of talk time - plenty of participation.")
        elif st >= 0.12:
            add(5, True, f"Students account for ~{st:.0%} of talk time - some participation.")
        else:
            add(-15, False, f"Students account for only ~{st:.0%} of talk time - mostly teacher talk.")
    q = s.get("teacher_questions_per_10min")
    if q is not None:
        if q >= 8:
            add(10, True, f"Teacher asks ~{q} questions per 10 min.")
        elif q < 3:
            add(-10, False, f"Teacher asks only ~{q} questions per 10 min.")
    mono = s.get("longest_teacher_monologue_s")
    if mono and mono > 300:
        add(-8, False, f"Longest uninterrupted teacher talk is {mono // 60} min {mono % 60} s.")
    if a:
        if a.get("snr_estimate_db", 99) < 15:
            add(-8, False, f"Audio is noisy (signal-to-noise about {a['snr_estimate_db']} dB).")
        if a.get("longest_silence_s", 0) > 60:
            add(-10, False, f"Dead air of {a['longest_silence_s']:.0f} s at "
                            f"{int(a['long_silences'][0]['start_s'])//60:02d}:{int(a['long_silences'][0]['start_s'])%60:02d}"
                            if a.get("long_silences") else "Long dead air.")
        if a.get("speech_activity_ratio", 1) < 0.4:
            add(-8, False, f"Someone is speaking only {a['speech_activity_ratio']:.0%} of the time.")
    if v:
        if v.get("content_on_screen_ratio", 0) > 0.3:
            add(5, True, f"Teaching content (slides/whiteboard) on screen {v['content_on_screen_ratio']:.0%} of the time.")
        if v.get("black_or_dark_ratio", 0) > 0.2:
            add(-10, False, f"Screen is black/dark {v['black_or_dark_ratio']:.0%} of the time.")
        if v.get("longest_static_stretch_s", 0) > 600:
            add(-5, False, f"Screen does not change for {v['longest_static_stretch_s'] // 60} min at a stretch.")
    if not s.get("words_total"):
        add(-25, False, "No intelligible speech was detected.")

    score = max(0, min(100, score))
    rating = "Poor" if score < 35 else "Average" if score < 55 else "Good" if score < 75 else "Excellent"
    return {
        "rating": rating,
        "confidence": "low",
        "summary": f"Rule-based estimate from measurable signals only (score {score:.0f}/100). "
                   "It cannot judge the content or tone of the teaching.",
        "dimensions": [],
        "strengths": strengths,
        "issues": issues,
        "recommendations": [],
        "misleading_signals": "",
        "score": round(score),
    }
