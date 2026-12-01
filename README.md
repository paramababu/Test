---
title: ClassInsight AI
emoji: 📊
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 6.32.0
python_version: "3.10"
app_file: gradio_app.py
pinned: false
---

# ClassInsight AI — Online Class Quality Intelligence

ClassInsight AI analyses a recording of an online children's class and rates it **Poor, Average,
Good or Excellent**. Every finding is tied to evidence from the actual recording: a transcript
segment, a video frame or a measured metric, each with a real timestamp.

It was built for the Humaniti AI 24-hour build challenge.

## Features

- **Upload & validation.** MP4/MOV/MKV/WebM files are checked for size, signature (magic bytes, not
  the client's MIME type or file name), duration, decodable audio and video, and missing streams.
  Path-traversal-safe naming, private temp storage, and cleanup on success *and* failure.
- **Media processing (local).** ffprobe metadata; audio metrics (SNR, noise floor, clipping, volume
  consistency, long pauses, speech activity); frames sampled at a configurable interval, with
  near-duplicates removed and beginning, middle and end anchors kept.
- **Transcription (local).** faster-whisper with real segment timestamps. Timestamps are validated,
  and empty or failed transcription is reported, never invented.
- **Teaching signals.** Teacher-vs-other-voice tagging by voice pitch, questions, praise,
  comprehension checks, turn-taking and the longest teacher stretch. These are deterministic and
  given to the AI as context.
- **Visual analysis.** Teaching content on screen (slides, whiteboard or text detected as fine
  strokes on a flat background), static or frozen screen, dark and blurred frames, and camera on.
  Faces are blurred before any frame leaves the server; appearance is never analysed.
- **Evidence-based AI assessment.** Claude reviews the transcript, metrics and key frames against
  six dimensions and returns structured JSON validated with Pydantic. Each evidence item must cite
  a real `S<n>` segment, `F<n>` frame or `M:<group>.<key>` metric. Unknown citations are removed,
  quotes are checked against the transcript, and a dimension with no verifiable evidence is
  excluded from the score. Invalid output gets exactly one corrective retry, then a controlled
  error.
- **Deterministic scoring in Python.** Configurable weights and thresholds, renormalised over the
  dimensions that could be assessed, with evidence coverage and confidence reported.
- **Professional UI.** Upload, then live processing stages driven by the real pipeline, then
  results: score, category, summary, dimension breakdown, timestamped evidence, technical quality,
  key frames, transcript, limitations and a JSON export.

## Architecture

```
classinsight/
├── app.py                         Streamlit entry (routing between the three screens)
├── config/settings.py             all limits, weights, thresholds (env vars, prefix CLASSINSIGHT_)
├── core/                          exceptions (user-safe messages), logging, constants/enums
├── models/                        Pydantic models: media evidence, AI output, final assessment/report
├── services/
│   ├── video_service.py           ffprobe/ffmpeg wrappers, media validation, decode check
│   ├── audio_service.py           audio extraction + technical metrics + pitch
│   ├── transcription_service.py   provider interface, local faster-whisper, timestamp validation
│   ├── frame_extraction_service.py interval sampling with real timestamps
│   ├── vision_analysis_service.py frame metrics, key-frame selection, face blurring
│   ├── teaching_analysis_service.py speaker tagging + interaction signals
│   ├── ai_assessment_service.py   prompt assembly, provider call, one corrective retry
│   ├── scoring_service.py         deterministic weighted scoring + categories
│   └── assessment_orchestrator.py end-to-end pipeline with real stage callbacks
├── ai/
│   ├── llm_provider.py            provider protocol + Anthropic implementation
│   ├── provider_factory.py        configured provider only (no silent fallback)
│   ├── prompts.py                 versioned system prompt + evidence formatting
│   └── response_parser.py         JSON extraction, schema validation, evidence grounding
├── ui/                            upload / processing / results pages, widgets, CSS theme
├── utils/                         file & URL validation (SSRF-safe), temp-workspace cleanup
└── evaluate.py                    CLI: run the pipeline over labelled sample folders
```

### Workflow

```
upload ─► validate (name, size, signature) ─► ffprobe metadata + limits + decode check
       ─► audio: extract ─► metrics ─► local transcription ─► speaker tags + teaching signals
       ─► frames: sample ─► metrics ─► key frames (dedup, anchors, faces blurred)
       ─► EvidencePack ─► Claude (structured JSON) ─► validate + ground evidence (retry once)
       ─► Python scoring (weights, thresholds, coverage) ─► report ─► temp files deleted
```

### Scoring

| Dimension | Weight |
|---|---|
| Explanation & clarity | 25% |
| Engagement & delivery | 20% |
| Interaction & participation | 20% |
| Pace & lesson flow | 15% |
| Audio delivery | 10% |
| Visual learning support | 10% |

`overall = Σ wᵢ·sᵢ / Σ wᵢ`, taken over the dimensions that were assessed with verifiable evidence.
Weights are renormalised, so a dimension that cannot be judged (for example, visual support in a
verbal-only class) neither lowers nor inflates the score.

- **Categories:** Excellent ≥ 80, Good ≥ 60, Average ≥ 40, otherwise Poor. These are initial
  assumptions to calibrate on labelled recordings with `python -m classinsight.evaluate`.
- **Evidence coverage:** the share of total weight that was assessed.
- **Confidence:** weighted mean of the dimension confidences × (0.5 + 0.5 × coverage).

Weights and thresholds are configurable (see `.env.example`) and validated: they must be
non-negative and finite, thresholds must strictly decrease, and Poor must start at 0.

## Technology stack

Python 3.10+, Gradio and Streamlit (custom CSS), Pydantic v2 and pydantic-settings, FFmpeg/ffprobe,
OpenCV, NumPy, faster-whisper (CTranslate2, CPU int8), the Anthropic Python SDK, pytest,
pytest-cov, Ruff and Docker.

## Installation & running locally

Requires `ffmpeg`/`ffprobe` on the PATH. The Gradio UI and core need Python 3.10+, and the Streamlit UI needs 3.11+.
`requirements.txt` = core + Gradio, `requirements-streamlit.txt` adds Streamlit, `requirements-dev.txt` adds test tools.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # then set ANTHROPIC_API_KEY
streamlit run app.py            # http://localhost:8501
```

The first transcription downloads the Whisper model (~140 MB for `base`) from Hugging Face.

## Configuration / environment variables

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | **Required for a quality rating.** Without it, the technical analysis still runs and the UI says no rating was produced. |
| `CLASSINSIGHT_LLM_PROVIDER` | `auto` | `auto` (uses whichever of the two API keys is set, Anthropic first), `anthropic`, `gemini`, or `none` (disables AI; nothing is sent anywhere). |
| `GEMINI_API_KEY` / `CLASSINSIGHT_GEMINI_MODEL` | — / `gemini-2.5-flash` | Used when the provider is `gemini`. |
| `CLASSINSIGHT_ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model. |
| `CLASSINSIGHT_LLM_EFFORT` | `high` | Reasoning effort. |
| `CLASSINSIGHT_SEND_FRAMES_TO_LLM` | `true` | Send face-blurred key frames. |
| `CLASSINSIGHT_MAX_FRAMES_TO_AI` | `8` | Max key frames sent. |
| `CLASSINSIGHT_TRANSCRIPTION_PROVIDER` | `local_whisper` | `local_whisper` or `none`. |
| `CLASSINSIGHT_WHISPER_MODEL` | `base` | `tiny`/`base`/`small`/`medium` (accuracy vs speed). |
| `CLASSINSIGHT_MAX_UPLOAD_MB` | `1024` | Upload size limit (also set `server.maxUploadSize` in `.streamlit/config.toml`). |
| `CLASSINSIGHT_MAX_DURATION_S` | `7200` | Duration limit. |
| `CLASSINSIGHT_FRAME_INTERVAL_S` | `5` | Frame sampling interval (widened automatically for long videos). |
| `CLASSINSIGHT_MAX_FRAMES_SCANNED` | `720` | Max frames analysed locally. |
| `CLASSINSIGHT_ALLOW_URL_INPUT` | `false` | Enable link input (SSRF-checked on every redirect). |
| `CLASSINSIGHT_DIMENSION_WEIGHTS` / `CLASSINSIGHT_CATEGORY_THRESHOLDS` | see above | JSON objects. |

### AI provider

Two providers are implemented:

- **Anthropic Claude** (default), through the official SDK with adaptive thinking, a JSON schema
  derived from the Pydantic model, and the server-side refusal fallback.
- **Google Gemini** (`CLASSINSIGHT_LLM_PROVIDER=gemini`), through the REST `generateContent` API in
  JSON mode. The key goes in a header, never the URL.

Both go through the same validation, evidence grounding, corrective retry and Python scoring.
**On Google's free (unpaid) Gemini tier, Google's terms allow submitted content to be used to
improve its products and to be read by human reviewers.** Do not send recordings of identifiable
children through a free key without the data owner's permission. Use a paid key, or
`CLASSINSIGHT_LLM_PROVIDER=none` for local-only analysis.

To add another provider, implement `LLMProvider.generate_json` in
`ai/llm_provider.py` and register it in `ai/provider_factory.py`. If the configured provider isn't
available, the app does **not** silently switch to another.

## Tests, coverage, lint

```bash
pytest --cov=classinsight --cov-report=term-missing
ruff check .
ruff format --check .
```

Tests generate their media with ffmpeg at run time (nothing is committed). The integration tests
run the real pipeline (ffmpeg, OpenCV, NumPy, scoring, grounding and the UI through Streamlit's
`AppTest`) with only the Claude API and the Whisper model replaced by fakes.

## Docker

```bash
cp .env.example .env   # set ANTHROPIC_API_KEY
docker compose up --build
```

The image runs as a non-root user, pre-downloads the Whisper model, and has a health check
(`/_stcore/health`). Compose mounts `/tmp` as tmpfs, so uploads and frames never touch persistent
disk.

## Deployment (Hugging Face Spaces, free Gradio tier)

The repository has two front ends over the same pipeline: `app.py` (Streamlit, for local and Docker use)
and `gradio_app.py` (Gradio, for the free Hugging Face **Gradio** Space). The front matter at the top of
this README configures the Space (`sdk: gradio`, `app_file: gradio_app.py`). `packages.txt` installs
ffmpeg, and `requirements.txt` installs the Python dependencies.

1. huggingface.co → **New Space** → SDK **Gradio**, template **Blank**, visibility **Public** so evaluators
   can open it without an account. On a free account, Gradio Spaces run on **ZeroGPU** hardware. That is fine:
   the app only uses the CPU side, so it uses no GPU quota.
2. **Settings → Variables and secrets** → add the secret `ANTHROPIC_API_KEY`. For Gemini instead, add the
   secret `GEMINI_API_KEY` and the variable `CLASSINSIGHT_LLM_PROVIDER` = `gemini`.
3. Push this repository to the Space:
   ```bash
   git clone https://github.com/paramababu/Test.git && cd Test
   git remote add space https://huggingface.co/spaces/<hf-username>/<space-name>
   git push space main   # password: a Hugging Face access token with write permission
   ```
4. Optional: instead of a server key, evaluators can pick **Anthropic Claude** or **Google Gemini** in the app,
   paste their own API key and press **Test key**. The test is a free metadata call; no tokens are used. The
   key is used only for that request and is never stored, logged or written into the report.
5. Wait for the build (Logs tab). The app is at `https://<hf-username>-<space-name>.hf.space`.

Run locally with `python gradio_app.py` (http://localhost:7860) or `streamlit run app.py` (http://localhost:8501).

## Privacy & security

**What leaves the server.** Only when AI assessment is enabled, the following go to Anthropic's
API: the transcript text, numeric metrics, and up to 8 key frames with detected faces blurred.
Raw audio and video never leave the server, because transcription runs locally.

**What is stored.** Nothing persists. Uploads are written under a server-chosen name in a
private `0700` temp folder, which is deleted when the analysis ends, including on errors. The
report is kept only in the browser session.

**Logging.** Logs record stage names and timings only: never transcripts, frame contents,
uploaded file names or secrets. Error messages shown to users are generic, and details go to the
logs.

**Input handling.**
- File names are sanitised, and the file type is checked from its signature bytes.
- Size and duration limits are enforced while streaming the upload to disk.
- URL input is **off by default**. When enabled, it allows only http(s) hosts that resolve to
  public IPs, and re-checks every redirect (SSRF protection).
- `ffmpeg` and `ffprobe` run with fixed argument lists and timeouts, never through a shell.

**Fairness.** The prompt forbids judging appearance or personal characteristics. Face detection is
used only to blur faces and to note whether a camera feed is on.

**Secrets.** API keys come from environment variables only. `.env` is git-ignored, and test
media and recordings are git-ignored.

> The challenge brief says recordings may only be processed by organiser-permitted services.
> Confirm Anthropic is permitted before enabling AI assessment on real recordings. Otherwise set
> `CLASSINSIGHT_LLM_PROVIDER=none`.

## Known limitations

- **Speaker tagging** uses pitch: the teacher is the dominant voice, and other voices are usually
  children. It can be wrong with high-pitched teachers or with several students on one channel,
  and it is reported as a guess.
- **Transcript quality.** Whisper `base` mis-hears some accented or noisy speech. Use `small` for
  accuracy at roughly 2–3× the time.
- **Visual heuristics.** Content detection and Haar-cascade face detection are simple heuristics.
  Face blurring may miss small or turned faces.
- **Thresholds and weights** are initial assumptions and have not yet been calibrated on the
  labelled sample recordings (see `classinsight.evaluate`).
- **Processing time.** Long classes take several minutes on CPU, mostly transcription.
- **AI judgement** depends on the model. Grounding prevents invented citations, but not every
  possible misinterpretation of real evidence.
