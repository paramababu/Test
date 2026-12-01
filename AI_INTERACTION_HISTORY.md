# ClassInsight AI: AI Interaction History

**Humaniti AI 24-hour build challenge · curated and redacted log · 1 December 2026**

## About this document

- **AI tool used:** Claude Code, Anthropic's AI coding agent, in one continuous working session
  (16:04–17:56 UTC). The agent read the brief, wrote and tested the code, debugged, and deployed,
  working through the developer's prompts.
- **Developer prompts** are reproduced **verbatim**, apart from redactions. Under each one, an
  **Engineering intent** line, written afterwards for this document, states what the prompt was
  asking for. It is a summary, not part of the original prompt.
- **AI responses** are **condensed** from the full transcript. Each one says what the AI did, found
  or recommended. The original replies were longer.
- **Redacted:** personal names, e-mail addresses, Google Drive links and IDs, the submission-form
  link, and all API keys and tokens.
- **Omitted as unrelated material, as the brief allows:**
  - configuration of the AI agent's own cloud sandbox (network allow-lists, local tooling);
  - raw command output and file contents;
  - repeated "is it building?" status checks, which are merged into one entry;
  - six messages about the submission form, the server-key deletion and preparing this log.
- **The sample recordings were never accessed.** The dataset folders were not visible to the AI,
  so no recording content appears anywhere in this document or in the project.

## Prompting approach

1. **Fast start.** The developer delegated with the brief and a one-line instruction, to get an
   initial reading of the task and a first prototype quickly.
2. **A full engineering specification** (Prompt 3, reproduced in full in Appendix A). It defines:
   - the objective, and priorities aligned with the brief's scoring weights (35/30/25/10);
   - the required architecture and technology stack;
   - explicit non-goals, such as *"Do not build a dummy application"* and *"Do not return hardcoded
     AI results"*;
   - evidence and honesty rules: observed / inferred / unknown, no invented timestamps, and *"Never
     fabricate successful execution"*;
   - deterministic scoring in code;
   - privacy and security requirements;
   - test and coverage targets, and a final validation checklist.
3. **Short, targeted iterations during deployment.** The developer fed back real platform
   constraints, CI warnings, container logs and screenshots, so each fix was based on evidence.
4. **Verification of the AI's claims.** The developer asked the AI to judge the solution against the
   brief, and asked directly whether the real dataset had been tested.

## How AI was used, at a glance

| Phase | What the AI did | What the developer decided |
|---|---|---|
| Understand the brief | Read the brief and summarised deliverables and scoring. Flagged the rule that recordings may be processed only with organiser-permitted services. | Gave the repository. Then rejected the first prototype in favour of a detailed engineering specification. |
| Build | Built ClassInsight AI to that specification: local transcription, audio and screen analysis, an evidence-grounded AI assessment, deterministic scoring, a UI, and 190+ tests. | Set the requirements: evidence for every claim, scoring in code, privacy rules, tests. |
| Review | Gave an honest gap analysis against the brief and its scoring weights. | Asked "is this the best way, as per the brief?" |
| Host | Added a Gradio front end, Python 3.10 support and ZeroGPU compatibility. Set up automatic deploys and fixed two Hugging Face build/start-up failures. | Chose free Hugging Face hosting, reported its constraints (Docker paid, ZeroGPU), and set up the accounts and secrets. |
| AI providers | Added Gemini next to Claude, plus a "bring your own key" mode with a free key test. | Supplied a Gemini key. Then decided evaluators should use their own keys, and removed the server key. |

## Key decisions where the developer steered the AI

1. **Raised the bar after the first prototype.** The developer replaced a quick first version with a
   detailed specification (Appendix A). It required every observation to be tied to real evidence,
   scores to be computed in code, failures to be honest, privacy safeguards, and real tests.
2. **Asked for a critical review, not just more code.** "Is this the best way we implemented, as per
   the doc?" The AI's answer named the two biggest gaps: the app had not been tested on real
   recordings, and it was not hosted yet.
3. **Adapted to real hosting constraints.** When Docker hosting turned out to be paid and free Gradio
   Spaces turned out to run on ZeroGPU, the developer reported this, and the app was re-targeted.
4. **Made the app usable by evaluators.** The developer asked for a provider selector and an API-key
   field with a test button, and then removed the server's own key, because free-tier keys can hit
   their limits.
5. **Checked the AI's claims.** The developer asked directly whether the real Drive videos had been
   used. The AI confirmed they had not.

---

## Conversation log

### Prompt 1 · 16:04

> The full details, the dataset link and what to submit are in the brief in the folder below. Please
> read all the instructions carefully before you start, and follow them exactly.
>
> Challenge folder (brief & dataset): [challenge folder link]

*Engineering intent:* Ingest the challenge brief and dataset, follow the stated requirements exactly, and identify blockers before building.

**AI (condensed):**
- Read the brief PDF from the shared folder and summarised it:
  - the required app behaviour;
  - the four deliverables: hosted link, GitHub repository, AI history, and an explanation of at
    most 300 words;
  - the scoring weights;
  - the ground rules.
- Reported two blockers:
  - The dataset subfolders (`average`, `quality issue`) appeared **empty** to the AI.
  - The brief allows recordings to be processed **only with organiser-permitted services**, and
    names none. The AI recommended asking the organiser before sending any recording to an external
    AI service.
- Proposed a design: gather evidence from the transcript, the audio signal and the screen, then
  have an AI judge it against a rubric.

### Prompt 2 · 16:09

> https://github.com/paramababu/Test.git

*Engineering intent:* Target repository for the deliverable: scaffold, test and commit a first working version.

**AI (condensed):**
- Built a first prototype:
  - a Streamlit app;
  - local speech-to-text (faster-whisper);
  - numpy audio metrics and OpenCV frame analysis;
  - Claude as a rubric-based judge with structured JSON output;
  - a rule-based fallback and a calibration command for labelled samples.
- Tested it on a synthetic "class" generated with text-to-speech, and pushed it.

### Prompt 3 · 16:29 (full text in Appendix A)

> **HUMANITI AI — AI CLASS QUALITY EVALUATOR** · *Autonomous Senior AI Engineer & Full-Stack Development
> Task* … "Build an AI-powered application named ClassInsight AI … The application must genuinely
> process an online class recording … Do not build a dummy application. Do not return hardcoded AI
> results … Every important AI observation must be grounded in evidence … The final score and category
> calculation must be implemented in Python … Mocking is permitted in unit tests only … Never fabricate
> successful execution."

*Engineering intent:* Full engineering specification: modular architecture, evidence-grounded AI assessment, deterministic scoring, privacy and security, test coverage, and deployment.

**AI (condensed):** rebuilt the project as **ClassInsight AI** to the specification.
- **Architecture:** modular layers for configuration, models, services (video, audio, transcription,
  frames, vision, teaching signals, scoring, orchestration), AI providers and prompts, UI, and
  utilities.
- **Input safety:**
  - file type checked from the file's signature bytes, not its name;
  - size and duration limits, and path-traversal-safe naming;
  - link input switched off by default and protected against requests to internal addresses;
  - private temporary folders, always deleted, including on failure.
- **Evidence grounding:**
  - The AI may cite only real transcript segments (`S12`), frames (`F7`) or metrics (`M:audio.snr_db`).
  - Code removes unknown citations, checks quotes against the transcript, and takes every
    timestamp from the cited source.
  - A dimension with no verifiable evidence is excluded from the score.
- **Deterministic scoring:**
  - weighted dimensions, with weights adjusted when a dimension can't be assessed;
  - configurable score bands for the four categories;
  - coverage and confidence reported.
- **Honest failure handling:** with no AI key, the technical report is still produced and no
  rating is invented. Invalid AI output gets one corrective retry, then a clear error.
- **UI:** upload, live progress through each processing stage, and a results report with
  timestamped evidence.
- **Problems found by tests and screenshots, then fixed:**
  - text slides weren't recognised as teaching content;
  - duplicate removal merged different slides;
  - noisy audio was rated "unknown" instead of "poor";
  - a settings-parsing crash;
  - leftover UI elements during processing;
  - a misleading rounded score.
- **Result:** 193 tests passing, 93% code coverage, and lint clean. The Docker image could not be
  built in the agent's environment, because the image registry rate-limited the download.

### Prompt 4 · 16:50

> Check which is best  
> Analyse all folder in the drive link it have video  
> I have a Gemini key free key

*Engineering intent:* Run the solution on the labelled dataset, compare approaches, and integrate an additional LLM provider (Google Gemini).

**AI (condensed):**
- The videos were still not visible, so they could not be analysed.
- Added **Google Gemini** as a second AI provider, with the same validation, grounding and scoring
  as Claude.
- **Warned** that on Google's free Gemini tier, submitted content may be used to improve Google's
  products. That matters for recordings of identifiable children, so the AI recommended getting the
  organiser's permission or using a paid tier.
- Recommended deciding between the two models by measuring agreement with the labelled samples,
  rather than guessing.

### Prompt 5 · 16:53

> My question is this is a best way we implemented? As per the doc they given

*Engineering intent:* Architecture review: assess the implementation against the brief's acceptance criteria and scoring weights.

**AI (condensed):** an honest review against the brief and its weights.
- **Strengths:** the architecture, evidence grounding and code quality.
- **Main risk:** the 35% "assessment quality" score was *unproven*, because the app had not been
  run on the real recordings, the score bands were uncalibrated, and it wasn't hosted yet.
- **Recommended, in priority order:**
  1. Evaluate on the labelled samples.
  2. Deploy, and check processing time on long classes.
  3. Optionally compare with Gemini analysing the whole video directly.
  4. Export the AI history.

### Prompt 6 · 16:54

> How we host

*Engineering intent:* Deployment strategy for a publicly accessible, hosted demo.

**AI (condensed):** recommended Hugging Face Spaces, and gave step-by-step instructions: create the
Space, add the API key as a secret, push the code, and test.

### Prompt 7 · 16:56

> Docker is paid gradio and static only free

*Engineering intent:* Platform constraint: only Gradio/static Spaces are free, so re-target the UI without changing the core pipeline.

**AI (condensed):**
- Added a **Gradio front end** (`gradio_app.py`) over the same pipeline, with live stage progress,
  an HTML report and a JSON download that leaves out the transcript.
- Uploaded files and exported reports are cleaned up.
- Tested in a browser on the synthetic lesson, and configured the repository as a Gradio Space.

### Prompt 8 · 17:01

> babuparaman/classinsight

*Engineering intent:* Deployment target identified: Hugging Face Space ID.

**AI (condensed):** checked the Space: public, Gradio, still empty. Explained the safe ways to get
the code into it without sharing any token in the chat.

### Prompt 9 · 17:04

> On the free tier, Gradio Spaces run on ZeroGPU. Subscribe to PRO for unlocking free cpu-basic flavor

*Engineering intent:* Runtime constraint: free Gradio Spaces run on ZeroGPU hardware, so ensure the app is compatible.

**AI (condensed):**
- Confirmed that a CPU-only app can run on ZeroGPU.
- Made the code **Python 3.10-compatible**, with a small fallback for the one newer language feature
  it used.
- Split the requirements: core plus Gradio for the Space, Streamlit separately.
- Ran the full test suite under both Python 3.10 and 3.13.

### Prompts 10–18 · 17:08–17:23: deployment set-up (merged)

> "Secrete" · *[two screenshots of Hugging Face settings]* · "push the workflow" · "is it building" ·
> "Node.js 20 is deprecated … actions/checkout@v4 …" · "is it building now" · *[two screenshots of GitHub
> Actions settings]* · "is it building now" · "GEMINI_API_KEY is added"

*Engineering intent:* Configure CI/CD secrets, trigger and monitor the deployment pipeline, resolve CI warnings, and provide the LLM credential.

**AI (condensed):**
- **Explained where each secret goes:** the AI key in the Space, the Hugging Face token in GitHub.
- **Automatic deploys:** added a GitHub Action that copies `main` to the Space on every push.
- **Found from the screenshots why the first sync was skipped:** the `HF_SPACE` variable was
  missing. Made the workflow default to the Space name, and removed the Node.js deprecation warning.
- **First build failed.** The AI reproduced Hugging Face's exact install command locally and found
  a version conflict: Hugging Face's Gradio package needs `pydantic` ≤ 2.12.5. Pinned that version.
- **Provider selection:** made it automatic, using whichever API key is configured.

### Prompt 19 · 17:28

> Runtime error  
> No @spaces.GPU function detected during startup  
> Container logs: … *[log trimmed]*

*Engineering intent:* Production incident: diagnose a start-up failure on ZeroGPU from the container logs, and fix it.

**AI (condensed):**
- ZeroGPU refuses to start an app that declares no GPU function.
- Since the app is CPU-only, the AI registered a **no-op GPU function**, imported before Gradio. It
  is never called.
- The Space then reached **RUNNING** on the latest commit.

### Prompt 20 · 17:35

> In the drive have video did u use and test it

*Engineering intent:* Verification check: confirm whether the real dataset was used in testing.

**AI (condensed):**
- **No.** The Drive videos were never accessible to the AI.
- Testing used only a synthetic one-minute lesson. AI calls were tested against a stand-in server.
- So there was **no evidence yet** of how the app rates a real class.
- Offered two ways forward: the developer tests on the hosted app, or the AI runs the labelled
  evaluation once the files are shared and permitted.

### Prompt 21 · 17:37

> How I buy api key for this.

*Engineering intent:* Procurement: obtain a production (paid) LLM API key and understand the running cost.

**AI (condensed):**
- Gave steps for a paid Anthropic key or a paid Gemini tier.
- Estimated about **$0.20–0.35 per one-hour class** with the default Claude model.
- Recommended setting a spending limit.
- Noted that paid API tiers don't use submitted data for training.

### Prompt 22 · 17:39

> Add field select provide and input apikey they will enter and test it?

*Engineering intent:* Feature: bring-your-own-key, with provider selection, secure key entry and credential validation.

**AI (condensed):** added **bring-your-own-key** to the app.
- A provider dropdown, a masked key field and a **Test key** button.
- The key test makes a free metadata call, so no tokens are spent.
- A typed key is used **only for that request**: never stored, logged or exported.
- A chosen provider without a key stops with a clear message instead of switching providers.
- **Verified:** a deliberately fake key entered in the browser was rejected by the real Anthropic API,
  and the key didn't appear in the server log.
- 233 tests passing.

### Prompt 24 · 17:46

> Remove Gemini key too... they can add any key bcz free won't work sometimes

*Engineering intent:* Hardening: remove the server-side key so evaluators use their own credentials, because free tiers can hit rate limits.

**AI (condensed):**
- Server secrets can only be deleted by the account owner, so the AI gave the steps. **The developer
  deleted the key.**
- Changed the app so that, with no server key, it offers only "Anthropic Claude" and "Google Gemini",
  shows the key field, and explains that visitors use their own key.
- Confirmed the Space restarted and was **running** without a server key.

---

## Problems found and fixed with AI assistance

| Problem | How it was found | Fix |
|---|---|---|
| Text slides not counted as teaching content | Measured frame statistics on a test lesson | "Flat background plus fine strokes" rule |
| Different slides merged as duplicates | Key-frame check on a test lesson | Higher-resolution thumbnails, lower threshold |
| Noisy audio labelled "unknown" | Unit test | Clarity decided from signal-to-noise and level |
| Comma-separated setting crashed start-up | Unit test | Settings field excluded from JSON decoding |
| Previous screen's widgets lingered during processing | Browser screenshot | Hide stale UI elements |
| Score "80" shown for a 79.8 "Good" | Browser screenshot | Show one decimal |
| Space build failed | Reproduced Hugging Face's install locally | Pinned pydantic 2.12.5 |
| Space refused to start on ZeroGPU | Space runtime error | No-op GPU function registered before Gradio |
| Background-worker crash not reported to the user | Unit test | Last-resort error handler |

## Verification status (honest)

**Verified:**
- 233 automated tests, run on Python 3.13 and 3.10. The tests use real media processing; only the
  AI service and the speech model are replaced by fakes.
- 93% code coverage on the core, and lint clean.
- Browser walkthroughs of both user interfaces.
- The hosted Space is running.
- A real Anthropic API call that rejected a fake key.

**Not yet verified at the time of this log:**
- A full rating produced with a live AI key.
- Results on the organiser's sample recordings, which were never accessible.
- The Docker image build.

---

## Appendix A: the developer's specification prompt (verbatim)

```text
HUMANITI AI — AI CLASS QUALITY EVALUATOR

Autonomous Senior AI Engineer & Full-Stack Development Task

You are acting as a Senior AI Engineer, Python Architect, AI Product Engineer, QA Engineer, and UI/UX Engineer.

Your task is to build a complete, working application for the Humaniti AI 24-Hour Build Challenge.

This is a practical AI engineering challenge. The application must genuinely process an online class recording and evaluate teaching quality using real evidence.

Do not build a dummy application.
Do not return hardcoded AI results.
Do not build only a UI prototype.
Do not stop at architecture or planning.

Inspect the project, plan the implementation, and then build the application end-to-end.

⸻

1. PROJECT OBJECTIVE

Build an AI-powered application named:

ClassInsight AI — Online Class Quality Intelligence

The application analyzes online teaching recordings and evaluates the quality of the class.

It must assign one of four quality categories:

* Poor
* Average
* Good
* Excellent

The assessment must be supported by meaningful observations extracted from the actual recording.

The evaluator may test the application using an unseen recording.

The application must genuinely process new videos and must not rely on:

* Hardcoded assessment results
* Predefined responses based on filenames
* Sample video IDs
* Mock data in the real application flow
* Fake processing progress
* Fabricated timestamps
* Generic AI feedback

Mocking is permitted in unit tests only.

⸻

2. CHALLENGE PRIORITIES

The application will be evaluated based on:

* Quality and usefulness of AI assessment — 35%
* Working application and code quality — 25%
* Problem-solving and effective use of AI — 30%
* Clarity of approach — 10%

Optimize the application for these evaluation criteria.

The quality of AI analysis is more important than unnecessary enterprise infrastructure.

Build a functional, reliable, well-designed application within a reasonable development scope.

⸻

3. AUTONOMOUS DEVELOPMENT INSTRUCTIONS

Work directly in the current project directory.

First:

1. Inspect all existing files.
2. Inspect the available environment and dependencies.
3. Identify whether an existing project needs to be preserved or improved.
4. Check available API credentials through environment variable names only.
5. Never print secret values.
6. Create an implementation plan.
7. Start implementing immediately after planning.

Do not ask me to approve every step.

Make reasonable engineering decisions independently.

If an API key is missing:

* Continue implementing the application.
* Create a configurable provider interface.
* Provide clear instructions for configuring the API.
* Do not fake successful AI analysis.
* Allow non-AI media processing and technical analysis to work independently where possible.

Do not stop after creating a plan.

⸻

4. TECHNOLOGY STACK

Use a practical stack suitable for a 4–5 hour challenge.

Frontend

* Streamlit
* Custom CSS
* Reusable UI components

Backend / Application Logic

* Python
* Modular service architecture
* Pydantic models for structured validation

Media Processing

* FFmpeg / ffprobe
* OpenCV for frame extraction where needed
* Audio extraction and analysis libraries

AI

* Multimodal LLM capable of analyzing text and images
* Speech-to-text model or API
* Provider abstraction so AI providers can be changed

Testing

* Pytest
* pytest-cov
* unittest.mock

Code Quality

* Ruff
* Python type hints

Deployment

* Docker
* Docker Compose where useful

Avoid unnecessary infrastructure.

Do not add Kubernetes, Redis, Celery, microservices, or a complex database unless there is a genuine requirement.

⸻

5. APPLICATION ARCHITECTURE

Build a modular architecture.

Use a structure similar to:

classinsight/
│
├── app.py
├── config/
│   └── settings.py
│
├── core/
│   ├── exceptions.py
│   ├── logging.py
│   └── constants.py
│
├── models/
│   ├── assessment.py
│   └── media.py
│
├── services/
│   ├── video_service.py
│   ├── frame_extraction_service.py
│   ├── audio_service.py
│   ├── transcription_service.py
│   ├── vision_analysis_service.py
│   ├── teaching_analysis_service.py
│   ├── scoring_service.py
│   └── assessment_orchestrator.py
│
├── ai/
│   ├── provider_factory.py
│   ├── llm_provider.py
│   ├── prompts.py
│   └── response_parser.py
│
├── ui/
│   ├── components/
│   ├── styles/
│   ├── upload_page.py
│   ├── processing_page.py
│   └── results_page.py
│
├── utils/
│   ├── file_validation.py
│   └── cleanup.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md

You may modify this structure if you have a better reason.

Maintain separation between:

* UI
* Media processing
* AI providers
* Business logic
* Scoring
* Validation
* Configuration

Do not place the entire application inside a single Python file.

⸻

6. VIDEO INPUT

Implement a functional video upload workflow.

Requirements:

* Upload video
* Support MP4 as the primary format
* Validate file size
* Validate video format
* Validate duration
* Validate whether audio exists
* Validate whether video frames can be decoded
* Display filename
* Display duration
* Display video resolution
* Display file size
* Show processing status
* Handle invalid and corrupted files

Use temporary storage safely.

Never trust filenames.

Prevent path traversal.

Clean temporary files after processing, including when processing fails.

Do not load entire large videos into memory unnecessarily.

Set configurable limits for:

* Maximum upload size
* Maximum duration
* Maximum frame count
* Frame sampling interval

⸻

7. VIDEO PROCESSING

Use FFmpeg and ffprobe when available.

Extract:

* Video duration
* Resolution
* FPS
* Audio stream information
* Audio duration
* Video metadata

Extract representative frames intelligently.

Suggested approach:

* Extract frames at configurable intervals.
* Avoid duplicate or nearly identical frames.
* Include frames from different parts of the lesson.
* Include the beginning, middle, and end.
* Limit the number of frames sent to AI.

Do not extract every frame of the video.

Use timestamps for all extracted frames.

Frame sampling should be configurable.

If video processing fails, return a meaningful error.

⸻

8. AUDIO ANALYSIS

Extract audio from the video.

Analyze meaningful technical and delivery signals:

* Audio clarity
* Background noise
* Volume consistency
* Speech continuity
* Silence duration
* Long pauses
* Speech rate, when available
* Audio clipping, when detectable

Calculate technical metrics separately from subjective teaching quality.

Do not conclude that:

* A teacher is poor because they speak slowly.
* A teacher is poor because they speak quietly.
* A teacher is poor because there are pauses.
* Loudness means engagement.
* Continuous speech means good teaching.

These signals must be interpreted contextually.

The audio analysis should support the final evaluation, not dominate it.

⸻

9. SPEECH TRANSCRIPTION

Implement actual transcription.

Requirements:

* Generate transcript from the extracted audio.
* Preserve transcript segments.
* Include timestamps when supported by the transcription provider.
* Handle transcription failures.
* Handle empty transcription.
* Handle unsupported languages gracefully.
* Allow the AI assessment to work with the available evidence if transcription is incomplete.

Never fabricate transcripts.

Never fabricate timestamps.

If transcription is unavailable, clearly report the limitation.

⸻

10. VISUAL ANALYSIS

Analyze sampled video frames.

Focus on instructional evidence:

* Teaching materials
* Slides
* Whiteboards
* Visual demonstrations
* Content visibility
* Text readability
* Relevant visual context
* Screen organization
* Visual distractions
* Use of educational resources
* Alignment between the teaching content and visuals

Do not judge:

* Physical attractiveness
* Skin color
* Facial appearance
* Personality based on appearance
* Sensitive personal characteristics

Do not assume that a teacher must use slides to teach effectively.

A teacher using a whiteboard or verbal explanation may deliver an excellent class.

The evaluation must be context-aware.

⸻

11. AI TEACHING ASSESSMENT

This is the most important module.

The AI must analyze the class using actual evidence from:

* Transcript
* Audio analysis
* Video frames
* Timestamps
* Technical quality metrics

Evaluate the following dimensions.

11.1 Explanation and Clarity

Analyze:

* Concept explanation
* Logical structure
* Examples
* Clarity of language
* Concept progression
* Whether explanations are appropriate for the lesson

11.2 Engagement and Teaching Delivery

Analyze:

* Teaching variation
* Examples
* Demonstrations
* Encouragement
* Activities
* Ability to maintain an instructional flow

Do not equate energetic behavior with effective teaching.

11.3 Interaction and Student Participation

Analyze:

* Questions asked by the teacher
* Opportunities for student participation
* Student responses, if audible
* Feedback to students, if observable
* Understanding checks

Important:

If student audio is unavailable, do not penalize the teacher for the absence of audible responses.

Distinguish:

* Teacher asking a question
* Student responding
* Teacher acknowledging the response

These are different forms of evidence.

11.4 Pace and Lesson Flow

Analyze:

* Reasonable pace
* Transition between topics
* Unnecessary interruptions
* Concept sequencing
* Pauses
* Repetition
* Whether the lesson is easy to follow

11.5 Audio Delivery

Analyze:

* Speech intelligibility
* Audio clarity
* Pronunciation clarity when relevant to intelligibility
* Noise
* Volume consistency
* Delivery pace

Separate technical audio issues from instructional quality.

11.6 Visual Learning Support

Analyze:

* Educational relevance of visual materials
* Readability
* Demonstrations
* Content organization
* Whether visual support improves the lesson

Visual support is optional depending on the teaching format.

⸻

12. EVIDENCE-BASED EVALUATION

Every important AI observation must be grounded in evidence.

The system must distinguish:

Observed

Directly supported by the transcript, audio metrics, or visual frame.

Inferred

Reasonable interpretation of the evidence, but not directly observed.

Unknown

Insufficient evidence to make a conclusion.

Do not present inferred or unknown information as observed facts.

For each evaluation dimension, return:

* Dimension name
* Score
* Explanation
* Evidence
* Timestamp
* Strengths
* Improvements
* Confidence
* Limitations

Example:

{
“dimension”: “Explanation and Clarity”,
“score”: 82,
“confidence”: 0.85,
“summary”: “The teacher explains the concept clearly using a relatable example.”,
“strengths”: [
“Introduces the topic in a structured manner”,
“Uses a practical example”
],
“improvements”: [
“Could check student understanding before introducing the next concept”
],
“evidence”: [
{
“timestamp_seconds”: 134,
“evidence_type”: “transcript”,
“observation”: “The teacher explains the concept using a practical example.”,
“confidence”: 0.91
}
],
“limitations”: []
}

The AI must not invent evidence.

Evidence timestamps must be derived from actual transcript segments or video frame timestamps.

⸻

13. SCORING SYSTEM

Implement a deterministic scoring engine.

The AI may provide dimension-level scores, but the final score and category calculation must be implemented in Python, not left entirely to free-form LLM reasoning.

Suggested dimensions:

Dimension	Weight
Explanation and clarity	25%
Engagement and delivery	20%
Interaction and participation	20%
Pace and lesson flow	15%
Audio delivery	10%
Visual learning support	10%

Make the weights configurable.

Normalize the weights if applicable.

Handle missing dimensions appropriately.

Do not automatically penalize missing evidence.

The score must not be distorted by a dimension that could not be assessed.

Implement configurable classification thresholds.

Suggested starting thresholds:

* 0–39: Poor
* 40–59: Average
* 60–79: Good
* 80–100: Excellent

These thresholds are initial assumptions and must be documented.

The score must be reproducible for the same validated assessment data.

Write dedicated unit tests for the scoring engine.

⸻

14. AI OUTPUT SCHEMA

Use Pydantic models to validate AI responses.

The final assessment must include:

{
“overall_score”: 0,
“category”: “Poor | Average | Good | Excellent”,
“confidence”: 0.0,
“evidence_coverage”: 0.0,
“dimensions”: [],
“strengths”: [],
“improvements”: [],
“summary”: “”,
“technical_quality”: {
“audio”: {},
“video”: {}
},
“limitations”: []
}

The final schema may be expanded.

Use structured outputs or JSON mode if supported by the selected provider.

Implement response parsing and validation.

If the AI returns malformed output:

1. Attempt safe parsing.
2. Retry once with a corrective prompt if appropriate.
3. If still invalid, return a controlled error.
4. Never fabricate a valid assessment from invalid output.

⸻

15. AI PROMPT ENGINEERING

Create dedicated AI prompts in a separate module.

The AI assessment prompt must:

* Explain the task clearly.
* Explain the scoring dimensions.
* Require evidence-based reasoning.
* Require timestamps.
* Prevent unsupported claims.
* Distinguish observed, inferred, and unknown information.
* Consider the context of teaching children.
* Avoid judging teachers by appearance.
* Avoid over-reliance on audio metrics.
* Avoid assuming student responses are required.
* Return structured JSON only.

Do not embed the entire AI prompt inside the UI or service implementation.

Keep prompts versioned and maintainable.

⸻

16. PROFESSIONAL UI/UX

Build a premium, modern AI analytics interface.

The application should look like a professional SaaS product.

Visual Direction

* Clean dashboard
* Modern typography
* Neutral background
* Professional color palette
* Carefully designed cards
* Consistent spacing
* Subtle borders and shadows
* Clear hierarchy
* Responsive layout

Avoid:

* Generic Streamlit default appearance
* Excessive gradients
* Excessive emojis
* Clutter
* Too many cards
* Huge empty spaces
* Fake charts

Main Screens

Screen 1 — Landing / Upload

Include:

* Product name: ClassInsight AI
* Short description
* Video upload area
* Supported formats
* Upload restrictions
* Analyze Class button

Screen 2 — Processing

Display actual processing stages:

* Upload validation
* Video metadata extraction
* Audio extraction
* Transcription
* Frame sampling
* AI analysis
* Scoring
* Report generation

Progress must represent actual work.

Do not create fake progress percentages.

If exact progress is unavailable, show the actual stage and a loading indicator.

Screen 3 — Assessment Results

Display:

* Overall score
* Quality category
* Assessment summary
* Dimension score breakdown
* Strengths
* Improvement opportunities
* Evidence with timestamps
* Technical audio/video quality
* Confidence and limitations

Provide clear visual distinction between:

* Excellent
* Good
* Average
* Poor

Do not use excessive visual decoration.

⸻

17. TESTING — MANDATORY

Create meaningful automated tests.

Use Pytest.

Unit tests

Test:

File validation

* Valid file
* Unsupported format
* Empty file
* Oversized file
* Invalid filename
* Malicious filename
* Invalid MIME type

Video processing

* Metadata extraction
* Invalid video
* Missing video stream
* Missing audio stream
* Frame extraction
* Corrupted media
* Duration limits

Mock external tools when appropriate.

Audio processing

* Audio extraction
* Silence detection
* Noise metrics
* Missing audio
* Invalid audio
* Audio processing failure

Transcription

* Valid transcript
* Empty transcript
* Provider error
* Timeout
* Invalid response
* Timestamp validation

AI assessment

* Valid structured response
* Invalid JSON
* Missing fields
* Invalid score
* Missing evidence
* Unsupported claims
* Provider failure
* Timeout

Scoring

* Weighted score
* Correct category
* Threshold boundaries
* Missing dimensions
* Weight normalization
* Invalid weights
* Invalid scores
* Deterministic results

Cleanup

* Temporary files removed after success
* Temporary files removed after failure

Integration tests

Test the complete pipeline using mocked external AI providers:

Upload
→ Validation
→ Media processing
→ Transcription
→ Frame extraction
→ AI assessment
→ Scoring
→ Report

Tests must validate the data flow between modules.

Do not mock the entire application in every test.

Test actual business logic.

⸻

18. COVERAGE AND QUALITY

Target:

* At least 80% coverage of critical business logic
* Strong coverage of scoring logic
* Strong coverage of input validation
* Strong coverage of orchestration
* Strong coverage of failure handling

Run:

pytest –cov=classinsight –cov-report=term-missing

Also implement:

ruff check .
ruff format –check .

Fix errors where possible.

Do not claim tests passed unless you actually ran them.

Do not claim coverage unless a coverage report was generated.

⸻

19. PRIVACY AND SECURITY

The videos may contain identifiable children.

Treat all recordings as confidential.

Implement:

* Private processing
* File validation
* Maximum file size
* Maximum duration
* Safe temporary storage
* Automatic cleanup
* No public video URLs by default
* No transcript logging
* No sensitive data in logs
* API keys through environment variables
* No secrets in Git
* SSRF protection for URL-based input
* Secure error messages
* No arbitrary filesystem access

Do not send recordings to third-party services without clearly identifying the provider and the data-processing implications.

Make provider usage configurable.

Document:

* What data leaves the local application
* Which AI providers are used
* What information is processed
* Any privacy limitations

If an AI provider is not allowed or configured, do not silently send data to an alternative provider.

⸻

20. FAILURE HANDLING

Handle:

* Invalid video
* Unsupported codec
* No audio
* No visual stream
* Transcription failure
* AI provider unavailable
* API rate limits
* Timeouts
* Invalid AI output
* Frame extraction failure
* Temporary disk issues

Display understandable messages.

Do not return fabricated assessments when a critical step fails.

Partial analysis may be allowed only when the limitations are clearly shown and confidence is adjusted accordingly.

⸻

21. DOCUMENTATION

Create a README containing:

* Project overview
* Features
* Architecture
* Workflow
* Technology stack
* Installation
* Environment variables
* API/provider configuration
* Running locally
* Running tests
* Coverage
* Docker usage
* Deployment
* Privacy and security
* Known limitations

Create:

* .env.example
* .gitignore
* requirements.txt
* Dockerfile

⸻

22. DEPLOYMENT

Make the application deployable.

Provide:

* Docker configuration
* Reproducible dependencies
* Environment configuration
* Health checks if applicable
* Proper startup instructions
* Production-safe error handling

Do not expose uploaded videos publicly.

Do not commit recordings, API keys, credentials, test videos, or sensitive transcripts.

⸻

23. IMPLEMENTATION EXECUTION

Work through the following phases:

Phase 1

Inspect repository and create implementation plan.

Phase 2

Set up architecture, configuration, models, and dependencies.

Phase 3

Implement media validation and video metadata extraction.

Phase 4

Implement audio extraction and technical analysis.

Phase 5

Implement transcription.

Phase 6

Implement intelligent frame extraction and vision analysis.

Phase 7

Implement evidence-based AI assessment.

Phase 8

Implement deterministic scoring.

Phase 9

Build professional Streamlit UI.

Phase 10

Implement unit and integration tests.

Phase 11

Run tests, linting, coverage, and fix failures.

Phase 12

Create README and deployment files.

Do not stop after any phase.

Continue until the application is implemented and validated.

⸻

24. FINAL VALIDATION

Before finishing:

* Run the application.
* Verify imports.
* Verify video processing.
* Verify file validation.
* Verify AI integration.
* Verify structured output.
* Verify scoring.
* Verify error handling.
* Run all tests.
* Run linting.
* Generate coverage report.
* Inspect the UI.
* Fix major defects.

Clearly report:

1. Features implemented
2. Architecture
3. AI provider and models used
4. How to run the application
5. Environment variables required
6. Tests executed
7. Actual test results
8. Coverage percentage
9. Known limitations
10. Remaining tasks, if any

Never fabricate successful execution.

⸻

25. START NOW

Begin by inspecting the current workspace.

Create a short implementation checklist.

Then immediately start implementing the application.

Make reasonable decisions independently.

Prioritize a genuinely working AI class assessment system over unnecessary complexity.

The final application should be something I can run, test with a new video, demonstrate to evaluators, and confidently explain during the challenge.
```
