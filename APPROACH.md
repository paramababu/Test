# Approach (brief explanation)

**Approach and why.** A class's quality shows in what is said, how it sounds and what is on
screen, so ClassInsight gathers evidence from all three before any AI judgement. Speech is
transcribed locally (faster-whisper), so audio never leaves the server. Voice pitch separates the
teacher from other voices, giving question, praise, comprehension-check and turn-taking signals.
Audio metrics (noise, clipping, pauses) and frame metrics (slides or whiteboard, frozen or dark
screen) are measured with numpy and OpenCV. An LLM (Claude or Gemini, using the evaluator's own
key) then scores six rubric dimensions from the transcript, the metrics and face-blurred key frames. It must cite real segment, frame or metric
IDs. Python validates those citations, takes timestamps from the sources rather than the model,
drops anything unverifiable, and computes the final weighted score and category itself. The
result is reproducible, and the AI cannot pick its own verdict.

**What worked / failed.**
- *Worked:* grounding by ID. Invented citations are removed, and misquotes are downgraded to
  "inferred".
- *Worked:* renormalising weights, so an unassessable dimension (e.g. no visuals) doesn't
  distort the score.
- *Failed, then fixed:* an edge-density "slides" detector missed text slides; a
  flat-background-plus-strokes rule replaced it.
- *Failed, then fixed:* noisy audio was labelled "unknown" instead of "poor".
- *Not verified live:* AI calls were tested against a stub server and a real key check. The sample recordings were
  not accessible during development, so thresholds are uncalibrated (`classinsight.evaluate` is
  ready for that).

**Limitations.**
- Pitch-based speaker tags are approximate.
- Whisper `base` mis-hears some speech.
- Visual detectors are heuristics.
- Thresholds are initial assumptions.
- Long classes take minutes on CPU.
- The AI's judgement can still misread genuine evidence.
