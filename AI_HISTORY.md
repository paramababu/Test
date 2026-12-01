# AI interaction history

Built with **Claude Code** (Anthropic), running in a cloud session. A full transcript
export of the session should be attached alongside this summary; personal details,
credentials and unrelated material are redacted.

## Session log (condensed)

1. **Prompt:** "The full details, the dataset link and what to submit are in the brief in the
   folder below. Please read all the instructions carefully … and follow them exactly."
   - Claude read the brief PDF from the shared Drive folder and summarised the
     deliverables and scoring weights.
   - It flagged two blockers: the video subfolders (`average`, `quality issue`) looked
     empty through the Drive connector, and the brief's rule that recordings may only be
     processed with organiser-permitted services. It suggested asking the organiser
     before sending any recording to a third-party AI service.
   - It proposed the design: evidence from speech, audio signal and screen, then an LLM
     judge with a rubric.

2. **Prompt:** the GitHub repository URL.
   - Claude scaffolded the project: ffmpeg extraction, a numpy audio analysis,
     faster-whisper transcription, OpenCV frame analysis, a Claude judge with a JSON
     schema, a rule-based fallback, a calibration CLI and the Streamlit UI.
   - **Design decisions taken with the AI:**
     - Transcribe locally rather than via an API, to keep raw audio on the app server
       (confidentiality rule).
     - Blur faces in the key frames before they go to the vision model; children may be
       identifiable.
     - Teacher/student split by voice pitch, since no diarisation model is available
       without extra tokens and children's voices are higher. The UI labels it as a guess.
     - Ask the judge to list "misleading signals" it discounted. This answers the brief's
       question about which signals might mislead.
     - Store only numeric features in `references.json`, so calibration data is safe to
       commit.
   - **Debugging:**
     - The first WAV reader assumed a 44-byte header (fragile). Switched to raw PCM from
       ffmpeg's stdout.
     - OpenCV 5 no longer ships Haar cascades, so the dependency is pinned to `<5`.
     - Model downloads were blocked by the sandbox network, so the needed Hugging Face
       hosts were allow-listed.
     - Digital silence produced a 100+ dB "SNR", so the noise floor is clamped at -90 dB.
     - The structured-output schema was inlined (no `$ref`) for compatibility.
   - **Testing:**
     - Generated a synthetic "class" (espeak teacher and student voices, a pause, a test
       pattern video) and ran the pipeline end to end. The transcript and speaker tags
       came out correct.
     - Checked the exact Claude request (model, adaptive thinking, JSON schema, refusal
       fallback, frames + evidence) against a local stub server.
     - Drove the Streamlit UI with a headless browser.

## Still to do once the recordings are accessible
- Run `python -m classq.calibrate DATASET_DIR --judge` on the labelled samples, review
  misclassifications and tune the rubric wording.
- Deploy to Hugging Face Spaces with an `ANTHROPIC_API_KEY` secret and test it with a
  recording.
