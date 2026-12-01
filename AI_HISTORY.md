# AI interaction history

Built with **Claude Code** (Anthropic) in a cloud session.

- **Curated, redacted history:** [`AI_INTERACTION_HISTORY.md`](AI_INTERACTION_HISTORY.md). It contains every
  development prompt (verbatim), condensed AI responses, the key decisions, the problems fixed and the
  verification status. The same content is submitted as a PDF.
- **This file:** a short summary of the key decisions.

## Session 1: first prototype (`classq`)

1. **Prompt:** read the challenge brief in the shared Drive folder and follow it exactly.
   - Claude read the brief and summarised the deliverables and weights.
   - It flagged that the recording subfolders looked empty through the Drive connector.
   - It flagged the rule that recordings may only be processed with organiser-permitted
     services, and suggested asking the organiser before sending recordings to any AI API.
2. **Prompt:** the GitHub repository URL.
   - Claude built a first Streamlit prototype: ffmpeg, a numpy audio analysis, local
     faster-whisper, OpenCV frames, a Claude judge and a calibration CLI.
   - It tested this on a synthetic espeak "class" and checked the Claude request against a stub
     server.

## Session 2: ClassInsight AI rebuild

**Prompt:** a detailed specification asking for a modular, tested, evidence-based app named
ClassInsight AI, covering architecture, validation, deterministic scoring, a Pydantic schema,
privacy, tests, coverage and Docker.

**Main design decisions made with the AI**
- **Evidence by ID.** The model may only cite `S<n>` segments, `F<n>` frames or
  `M:<group>.<key>` metrics that it was actually given. The parser resolves timestamps from those
  sources, so the model can't invent timestamps. Unknown IDs are removed and quotes are checked.
- **Python owns the verdict.** The LLM returns dimension scores only. Weighted scoring, weight
  renormalisation for unassessable dimensions, thresholds, coverage and confidence are all
  deterministic code.
- **Honest failure modes.**
  - No API key: the technical report is still produced, with no rating.
  - Invalid AI output: one corrective retry, then a controlled error.
  - Dimensions with no verifiable evidence are excluded from the score.
- **Privacy.**
  - Transcription runs locally, and faces are blurred before frames go to the AI.
  - Temp folders are `0700` and removed in `finally`.
  - Transcripts are never logged.
  - URL input is off by default and SSRF-checked on every redirect.

**Debugging found by tests or by looking at real output**
- Text slides weren't detected as "content": their edge density is only about 0.012. A
  flat-background-plus-strokes rule replaced the edge-density check.
- Key-frame dedup merged distinct slides. The fix was higher-resolution thumbnails and a lower
  threshold.
- Noisy audio was classified as "unknown" instead of "poor", because no frame passed the speech
  threshold. Clarity is now decided from SNR and level.
- A comma-separated `CLASSINSIGHT_ALLOWED_EXTENSIONS` crashed settings parsing, because
  pydantic-settings tried to JSON-decode it. The field is now marked `NoDecode`.
- **UI fixes:**
  - Stale upload widgets lingered under the processing view. All views now render in a single
    shared placeholder.
  - The page title was clipped at the top.
  - The score ring showed "80" for a 79.8 "Good" result. It now shows one decimal.

**Verification run**
- Ruff passes (lint and format check). The pytest suite passes with branch coverage measured
  over `classinsight` (results are in the final session message).
- **Synthetic lesson:** a 63-second espeak lesson with three slides and a teacher and student
  voice. On it, the real pipeline transcribed correctly, split teacher from student, and picked
  the three distinct slides as key frames.
- **UI walkthrough:** upload, processing and results were checked in a headless browser, using a
  local stub in place of the Claude API.
- **Not verified:**
  - A live Claude call (no API key in the development sandbox).
  - The Docker build (Docker Hub rate-limited the base-image pull, and the mirror was blocked by
    the sandbox network).

## Session 3: hosting on Hugging Face

- **Gradio front end.** Docker Spaces aren't free, so a Gradio front end (`gradio_app.py`) was added over the same
  pipeline. Free Gradio Spaces run on ZeroGPU, which led to three fixes:
  - Python 3.10 compatibility.
  - A pydantic pin compatible with the Gradio package Hugging Face installs. Found by reproducing Hugging Face's
    install command locally.
  - A no-op `@spaces.GPU` function, so the CPU-only app passes ZeroGPU's start-up check.
- **Automatic deploys.** A GitHub Action mirrors `main` to the Space.
- **Gemini provider** added, plus `auto` provider selection by whichever key is set.
- **Bring your own key.** Users can choose a provider, paste their own key, and check it with a free "Test key"
  call. A fake key was confirmed to be rejected by the real Anthropic API.

## Still to do
- Confirm with the organiser that Anthropic may process the recordings.
- Run `python -m classinsight.evaluate <samples>` on the labelled recordings and tune thresholds
  and prompt wording.
- Deploy (HF Spaces, Docker SDK) with the `ANTHROPIC_API_KEY` secret and test it with an unseen
  recording.
