"""ClassInsight AI - Gradio front end (used for the free Hugging Face Gradio Space).

Same pipeline, AI and scoring as the Streamlit app; only the UI layer differs.
"""

from __future__ import annotations

# Hugging Face's free Gradio Spaces run on ZeroGPU hardware, which refuses to start an app that
# declares no @spaces.GPU function. ClassInsight runs entirely on CPU, so it registers this no-op
# function only to satisfy that start-up check; it is never called. Outside Spaces it is skipped.
try:
    import spaces
except ImportError:  # not running on Hugging Face Spaces
    spaces = None

if spaces is not None:

    @spaces.GPU(duration=5)
    def _zerogpu_startup_check() -> None:
        return None


import contextlib
import json
from html import escape
import os
import queue
import tempfile
import threading
import time

import gradio as gr

from classinsight.ai.provider_factory import build_provider, check_provider, provider_status
from classinsight.config.settings import get_settings
from classinsight.core.constants import Stage
from classinsight.core.exceptions import ProviderNotConfiguredError
from classinsight.services.assessment_orchestrator import AssessmentOrchestrator, run_safely
from classinsight.ui.components.html_parts import theme_css
from classinsight.ui.report_html import error_html, report_html, stages_html

GRADIO_CSS = """
.gradio-container { background: var(--ci-bg) !important; max-width: 1180px !important; margin: auto; }
.ci-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }
.ci-root details summary { cursor: pointer; color: var(--ci-accent); font-size: .88rem; margin: .2rem 0; }
.ci-pre { white-space: pre-wrap; font-size: .82rem; max-height: 420px; overflow: auto; background: #f9fafb;
  border: 1px solid var(--ci-border); border-radius: 8px; padding: .7rem; }
.ci-hero h1 { margin-top: .2rem; }
.ci-root, .ci-hero, .ci-card, .ci-note { color: var(--ci-text); }
"""

# The report uses a light palette; keep Gradio in its light theme so text stays readable.
FORCE_LIGHT_JS = """
() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url.href);
  }
}
"""


def _intro(settings) -> str:
    ready, status = provider_status(settings)
    exts = ", ".join(e.lstrip(".").upper() for e in settings.allowed_extensions)
    note = ""
    server = f" · server AI provider: {status}" if ready else ""
    if not ready:
        note = (
            "<div class='ci-note'><b>Bring your own AI key.</b> Choose Anthropic Claude or Google Gemini below, "
            "paste your API key and press “Test key”. The key is used only for your request and is never stored. "
            "Untick “Run AI assessment” for the technical analysis only.</div>"
        )
    return (
        "<div class='ci-hero'><div class='ci-kicker'>Humaniti AI · Class quality intelligence</div>"
        "<h1>ClassInsight AI</h1><p>Upload a recording of an online class. ClassInsight listens to the lesson, "
        "reads the screen, and rates it <b>Poor</b>, <b>Average</b>, <b>Good</b> or <b>Excellent</b>. Every finding "
        "is linked to a moment in the recording.</p>"
        f"<p class='ci-small'>Supported: {exts} (MP4 recommended) · max {settings.max_upload_mb} MB · "
        f"max {settings.max_duration_s // 60} min{server}</p></div>{note}"
    )


PRIVACY = (
    "**What happens to the recording?** It is processed in a private temporary folder and deleted when the "
    "analysis ends (also on failure). Speech is transcribed on this server. If AI assessment is on, only the "
    "transcript, numeric metrics and a few key frames with faces blurred are sent to the selected AI provider. "
    "An API key you enter is used only for your request: it is not stored, logged or included in the report."
)

KEY_HINT = {
    "server": "Uses the key configured on this server (if any).",
    "anthropic": "Get a key at console.anthropic.com → API Keys.",
    "gemini": "Get a key at aistudio.google.com → Get API key.",
}


def provider_choices(settings) -> list[tuple[str, str]]:
    """Provider options. "Server default" is offered only when the host has configured a key;
    otherwise users always choose a provider and paste their own key."""
    ready, status = provider_status(settings)
    own = [("Anthropic Claude", "anthropic"), ("Google Gemini", "gemini")]
    return [(f"Server default ({status})", "server"), *own] if ready else own


def on_provider_change(choice: str):
    return gr.update(visible=choice != "server", value="", info=KEY_HINT.get(choice, "")), ""


def test_key(choice: str, api_key: str) -> str:
    """Validate the selected provider/key with a free metadata call (no tokens are spent)."""
    ok, message = check_provider(get_settings(), choice, api_key)
    color, icon = ("#067647", "✓") if ok else ("#b42318", "✗")
    return f"<div class='ci-small' style='color:{color};font-weight:600'>{icon} {escape(message)}</div>"


REPORT_DIR = os.path.join(tempfile.gettempdir(), "classinsight_reports")


def _purge_old_reports(max_age_s: float = 3600) -> None:
    """Exported JSON summaries are short-lived: delete any older than an hour."""
    os.makedirs(REPORT_DIR, mode=0o700, exist_ok=True)
    now = time.time()
    for name in os.listdir(REPORT_DIR):
        full = os.path.join(REPORT_DIR, name)
        with contextlib.suppress(OSError):
            if now - os.path.getmtime(full) > max_age_s:
                os.remove(full)


def analyse(path: str | None, use_ai: bool, choice: str = "server", api_key: str | None = None):
    """Generator: streams real stage progress, then the report."""
    settings = get_settings()
    hidden = gr.update(value=None, visible=False)
    if not path:
        yield error_html("Please choose a recording first."), "", hidden
        return
    llm = None
    if use_ai and (choice != "server" or provider_status(settings)[0]):
        try:
            llm = build_provider(settings, choice, api_key)
        except ProviderNotConfiguredError as e:
            with contextlib.suppress(OSError):
                os.remove(path)
            yield error_html(f"{e.user_message} (or untick “Run AI assessment”)."), "", hidden
            return

    states: dict[Stage, tuple[str, str]] = {}
    events: queue.Queue = queue.Queue()
    result: dict = {}

    def on_stage(stage, state, detail):
        events.put((stage, state, detail))

    def work():
        try:
            orch = AssessmentOrchestrator(settings, llm=llm, use_llm=use_ai)
            with open(path, "rb") as fh:
                size = os.path.getsize(path)
                result["report"], result["error"] = run_safely(
                    lambda: orch.run_upload(fh, os.path.basename(path), size, None, on_stage=on_stage)
                )
        except Exception:  # last-resort guard so the page always gets an answer
            result["report"], result["error"] = None, "An unexpected error occurred while analysing the recording."
        finally:
            # Gradio keeps its own copy of the upload; remove it as soon as we are done.
            with contextlib.suppress(OSError):
                os.remove(path)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    yield stages_html(states), "", hidden
    while thread.is_alive() or not events.empty():
        try:
            stage, state, detail = events.get(timeout=0.5)
        except queue.Empty:
            continue
        states[stage] = (state, detail)
        yield stages_html(states), "", hidden
    thread.join()

    if result.get("error"):
        for stage, (state, _) in list(states.items()):
            if state == "running":
                states[stage] = ("failed", "")
        yield stages_html(states, "Analysis stopped"), error_html(result["error"]), hidden
        return

    report = result["report"]
    # Downloadable summary without transcript or frames (keeps the exported file less sensitive).
    _purge_old_reports()
    fd, out_path = tempfile.mkstemp(suffix=".json", prefix="classinsight_report_", dir=REPORT_DIR)
    with os.fdopen(fd, "w") as out:
        json.dump(report.model_dump(exclude={"key_frames", "transcript"}), out, indent=2, default=str)
    yield (
        stages_html(states, "Analysis complete"),
        report_html(report, settings.category_thresholds),
        gr.update(value=out_path, visible=True),
    )


def build() -> gr.Blocks:
    settings = get_settings()
    ready, _ = provider_status(settings)
    with gr.Blocks(title="ClassInsight AI", delete_cache=(1800, 3600)) as demo:
        gr.HTML(_intro(settings))
        with gr.Row(equal_height=False):
            with gr.Column(scale=3):
                video = gr.File(label="Class recording", file_types=list(settings.allowed_extensions), type="filepath")
            with gr.Column(scale=2):
                use_ai = gr.Checkbox(
                    value=True, label="Run AI assessment", info="Untick to run only the local technical analysis."
                )
                provider = gr.Dropdown(
                    choices=provider_choices(settings),
                    value="server" if ready else "gemini",
                    label="AI provider",
                )
                api_key = gr.Textbox(
                    label="API key",
                    type="password",
                    placeholder="Paste your API key",
                    info=KEY_HINT["server" if ready else "gemini"],
                    visible=not ready,
                )
                with gr.Row():
                    check = gr.Button("Test key", variant="secondary", size="sm")
                    key_status = gr.HTML()
                run = gr.Button("Analyze class", variant="primary")
                gr.Markdown(PRIVACY)
        stages = gr.HTML()
        report = gr.HTML()
        download = gr.File(label="Download report (JSON, no transcript)", visible=False, interactive=False)
        provider.change(on_provider_change, inputs=provider, outputs=[api_key, key_status])
        check.click(test_key, inputs=[provider, api_key], outputs=key_status)
        run.click(analyse, inputs=[video, use_ai, provider, api_key], outputs=[stages, report, download])
    return demo


if __name__ == "__main__":
    s = get_settings()
    build().queue(default_concurrency_limit=1).launch(
        css=theme_css() + GRADIO_CSS,
        theme=gr.themes.Base(),
        js=FORCE_LIGHT_JS,
        max_file_size=f"{s.max_upload_mb}mb",
        server_name=os.environ.get("GRADIO_SERVER_NAME", "0.0.0.0"),  # noqa: S104 - container/Space binding
    )
