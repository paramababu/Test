# ClassInsight AI: Refined Prompts (retrospective)

**A companion to the AI interaction history · 1 December 2026**

This document shows how each prompt used during the build *could be written* as a fully specified
engineering prompt. **The refined versions were written after the build, as a retrospective.** They
were not sent to the AI during development. The prompts actually used are recorded verbatim in the
AI interaction history.

What the refined versions add, compared with the originals:

- **Context:** what already exists, and which constraints apply.
- **A precise goal and scope:** what to change, and what to leave alone.
- **Acceptance criteria:** how we will know the task is done.
- **Guardrails:** privacy, security, and honesty about anything that wasn't verified.
- **The expected output:** what the AI should report back.

---

## 1 · Starting from the brief

**Original:** *"The full details, the dataset link and what to submit are in the brief in the folder
below. Please read all the instructions carefully before you start, and follow them exactly."*

**Refined:**
> Read the challenge brief in the shared folder before writing any code. Then give me:
> 1. The required deliverables, the evaluation weights and the hard rules (deadline, individual work,
>    data handling).
> 2. Any blockers: missing or inaccessible data, and any requirement that is ambiguous.
> 3. A proposed solution design with its trade-offs: which signals to extract from speech, audio and
>    video, how the AI will judge them, and how we will validate the result.
>
> Constraint: the recordings may include identifiable children. Do not send recordings to any
> external service until we confirm which services the organiser permits.

## 2 · Target repository

**Original:** *"https://github.com/paramababu/Test.git"*

**Refined:**
> Use `github.com/paramababu/Test` as the delivery repository. Build a first working version that
> accepts a recording, extracts evidence and returns a rated assessment. Commit to `main` with a
> README covering setup and usage. Never commit recordings, transcripts or secrets. Run it end to end
> on a synthetic test recording and report what was verified and what was not.

## 3 · Full engineering specification

**Original:** a detailed specification. It is reproduced in Appendix A of the interaction history and
was already written at this level.

## 4 · Evaluate on the dataset and add a second provider

**Original:** *"Check which is best / Analyse all folder in the drive link it have video / I have a
Gemini key free key"*

**Refined:**
> 1. Run the full pipeline on every recording in the labelled dataset folders. Report the predicted
>    category, the score and the expected label (from the folder name) for each recording, plus
>    exact-match accuracy and a confusion summary.
> 2. Add Google Gemini as a second LLM provider behind the existing provider interface. It must use
>    the same schema validation, evidence grounding and deterministic scoring.
> 3. Compare Claude and Gemini on the same recordings and recommend one, with evidence.
>
> Constraints: confirm the data-usage terms of a free-tier key before sending recordings of children.
> If the dataset is inaccessible, say so and stop; do not substitute synthetic results.

## 5 · Review against the brief

**Original:** *"My question is this is a best way we implemented? As per the doc they given"*

**Refined:**
> Review the current implementation critically against the brief's requirements and its scoring
> weights (35% assessment quality, 30% problem-solving and use of AI, 25% working app and code
> quality, 10% clarity). For each criterion:
> - rate how well we meet it;
> - name the gaps;
> - say what evidence is missing.
>
> Then give a prioritised list of the changes that would most improve the score. Be candid: say what
> is unproven, not just what is built.

## 6 · Hosting strategy

**Original:** *"How we host"*

**Refined:**
> Recommend a hosting option for a publicly accessible demo. Requirements:
> - free or low cost;
> - enough RAM and CPU for local speech-to-text;
> - ffmpeg available;
> - secrets management for API keys;
> - no persistent storage of uploads.
>
> Compare two or three options, then give step-by-step deployment instructions for the recommended one.

## 7 · Platform constraint

**Original:** *"Docker is paid gradio and static only free"*

**Refined:**
> Constraint update: on Hugging Face's free tier only Gradio and static Spaces are available, so
> Docker is out. Add a Gradio front end that reuses the existing pipeline unchanged:
> - upload;
> - live progress for each processing stage;
> - the full report;
> - a JSON export without the transcript.
>
> Keep the Streamlit UI for local use. Configure the repository as a Gradio Space, cover the new UI
> with tests, and verify it in a browser.

## 8 · Deployment target

**Original:** *"babuparaman/classinsight"*

**Refined:**
> The target Space is `babuparaman/classinsight`. Check its current state. Then set up a deployment
> path that never needs a token pasted into chat, and list exactly which secrets I must configure,
> and where.

## 9 · Runtime constraint

**Original:** *"On the free tier, Gradio Spaces run on ZeroGPU. Subscribe to PRO for unlocking free
cpu-basic flavor"*

**Refined:**
> Constraint update: free Gradio Spaces run on ZeroGPU hardware, and the CPU-basic tier needs a paid
> plan. Make the app run correctly on ZeroGPU:
> - check the Python version and dependency compatibility;
> - make sure no GPU quota is consumed by a CPU-only workload.
>
> Run the full test suite on the target Python version before pushing.

## 10 · CI/CD set-up and monitoring

**Originals (several short messages):** *"Secrete", "push the workflow", "is it building", "Node.js 20
is deprecated …", "GEMINI_API_KEY is added"*

**Refined:**
> Set up continuous deployment from GitHub `main` to the Space using GitHub Actions, with the HF token
> stored as a repository secret. After each push:
> - confirm that the workflow ran and actually synced;
> - monitor the Space build to a final state;
> - report the root cause of any failure, with evidence.
>
> Also fix CI deprecation warnings, such as the Node 20 actions runtime. The Gemini API key is now
> configured as a Space secret.

## 11 · Production incident

**Original:** *"Runtime error / No @spaces.GPU function detected during startup / Container logs: …"*

**Refined:**
> Incident: the Space fails at start-up with "No @spaces.GPU function detected during startup".
> Container logs are attached. Find the root cause, apply the smallest correct fix that keeps the app
> CPU-only, add a test for it, deploy, and confirm the Space reaches RUNNING on the new commit.

## 12 · Verification check

**Original:** *"In the drive have video did u use and test it"*

**Refined:**
> State precisely which data the system has been tested on so far. For each test, say whether it used
> real organiser recordings, synthetic media, or mocked AI responses. List what is still unverified,
> and the fastest way to verify it.

## 13 · API key procurement

**Original:** *"How I buy api key for this."*

**Refined:**
> Explain how to get a paid production API key from Anthropic and from Google Gemini. Include:
> - the set-up steps, and how to set spending limits;
> - the data-usage terms of paid versus free tiers;
> - an estimated cost per one-hour class, based on our actual token usage per request.

## 14 · Bring-your-own-key feature

**Original:** *"Add field select provide and input apikey they will enter and test it?"*

**Refined:**
> Feature: let users choose an LLM provider (Claude or Gemini) and enter their own API key in the UI.
> Requirements:
> - a masked key field;
> - a "Test key" action that validates the key and the model without spending tokens;
> - the key is used only for that request: never stored, logged or exported;
> - no silent fallback to another provider;
> - clear error messages for invalid keys, missing keys and quota limits.
>
> Add unit and integration tests, and verify the key test against the real provider API with a
> deliberately invalid key.

## 15 · Remove the server-side key

**Original:** *"Remove Gemini key too... they can add any key bcz free won't work sometimes"*

**Refined:**
> Switch the deployment to bring-your-own-key only. Remove the server-side Gemini key, because free
> tiers can hit rate limits during evaluation. When no server key exists, the UI should:
> - hide the "server default" option;
> - show the provider choice and the key field;
> - explain that the key is used only for that request.
>
> Confirm that the Space restarts cleanly without a server key.
