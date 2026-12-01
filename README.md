---
title: Class Quality Assessor
emoji: 🎓
colorFrom: blue
colorTo: green
sdk: streamlit
app_file: app.py
pinned: false
---

# Class Quality Assessor

Upload a recording of an online children's class (or paste a link) and get a rating of
**Poor / Average / Good / Excellent**, with timestamped observations, per-dimension
scores and suggestions for the teacher.

## How it works

```
recording ──ffmpeg──► audio ──► faster-whisper (local) ──► timestamped transcript
    │                   │                                    + pitch-based teacher/student tags
    │                   └──► signal analysis (numpy): silence, dead air, noise, clipping
    └──► frames every 2 s ──► OpenCV: faces/camera, slides & whiteboard, frozen/black screen,
                                       scene changes; 8 key frames with faces blurred
                                   │
          transcript + metrics + key frames + calibration references
                                   ▼
               Claude (claude-opus-5-5, structured JSON output)
               rubric-based judgement ──► rating, evidence, recommendations
```

* **Speech:** teacher vs. student talk share, questions per 10 min, speaker turns,
  longest teacher monologue, speaking rate.
* **Audio:** speech activity, signal-to-noise, long silences (dead air), clipping.
* **Screen:** camera on/faces visible, teaching content on screen, static/frozen screen,
  black screen, blur, and a timeline of how the screen changed.
* **Judge:** Claude reads the transcript and metrics against a written rubric, and looks at
  the key frames. Every observation has to cite a timestamp, a quote or a number. It also
  says which automated signals it discounted (e.g. "high speech activity is one person
  talking non-stop").
* **Calibration:** `python -m classq.calibrate DATASET_DIR` runs the labelled sample
  recordings through the pipeline and saves their *numeric features only* to
  `references.json`. The judge gets the per-level median profile, and the UI shows which
  labelled samples a new class is closest to.
* **Fallback:** without an API key the app still runs and gives a transparent rule-based
  rating (clearly labelled low-confidence).

## Run locally

Needs Python 3.10+ and `ffmpeg` on the PATH.

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...        # optional - without it you get the rule-based fallback
streamlit run app.py
```

Optional environment variables: `CLAUDE_MODEL` (default `claude-opus-5-5`),
`WHISPER_MODEL` (default `base`; `small` is more accurate but slower).

## Deploy (Hugging Face Spaces)

1. Create a new Space → SDK **Streamlit** → hardware *CPU basic* is enough.
2. Push this repository to the Space (the front matter above configures it;
   `packages.txt` installs ffmpeg).
3. In *Settings → Variables and secrets*, add a secret `ANTHROPIC_API_KEY`.

Streamlit Community Cloud works the same way: point it at `app.py` and put
`ANTHROPIC_API_KEY` in the app's secrets.

## Calibrate on the sample recordings

```bash
# DATASET_DIR/<level folder>/<recordings>  e.g. dataset/average/..., dataset/quality issue/...
python -m classq.calibrate DATASET_DIR            # writes references.json
python -m classq.calibrate DATASET_DIR --judge    # also prints predicted vs. true labels
```

Folder names are mapped to labels by keyword (`excellent`, `good`, `average`,
`poor` / `quality issue`).

## Privacy

* Recordings are never committed (`.gitignore` blocks media files) and uploads are
  deleted after analysis.
* Speech-to-text runs on the app's own server. Only the transcript, numeric metrics and
  8 face-blurred frames go to the Claude API; frames can be switched off in the sidebar.
* `references.json` holds numbers only - no media, transcripts or images.

## Project layout

| File | Purpose |
|---|---|
| `app.py` | Streamlit UI |
| `classq/media.py` | download (direct URL / Google Drive), ffprobe, audio & frame extraction |
| `classq/audio.py` | loudness, silence, noise, clipping, pitch estimation |
| `classq/transcribe.py` | faster-whisper transcription, teacher/student tagging, interaction metrics |
| `classq/visual.py` | frame metrics, screen timeline, face-blurred key frames |
| `classq/pipeline.py` | runs the steps above for one recording |
| `classq/judge.py` | rubric, JSON schema, Claude call, rule-based fallback |
| `classq/references.py`, `classq/calibrate.py` | calibration against labelled samples |
