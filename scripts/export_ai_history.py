"""Build a redacted, human-readable AI interaction history from Claude Code session transcripts.

Usage:
    python scripts/export_ai_history.py ~/.claude/projects/<project>/<session>.jsonl [...more.jsonl] OUT.md

Keeps the developer's prompts, the assistant's replies and a one-line summary of each tool action.
Drops tool output, internal reasoning and automated system notices, and redacts names, e-mail
addresses, Google Drive IDs/links and anything shaped like an API key or token.
"""

import json
import re
import sys
from datetime import datetime, timezone

files, out = sys.argv[1:-1], sys.argv[-1]

DRIVE_ID = re.compile(r"\b1[A-Za-z0-9_-]{32}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
KEYS = [
    re.compile(p)
    for p in [
        r"sk-ant-[\w-]+",
        r"AIza[\w-]{20,}",
        r"\bhf_[A-Za-z0-9]{20,}",
        r"\bghp_[A-Za-z0-9]{20,}",
        r"github_pat_[\w]{20,}",
        r"\bya29\.[\w.-]+",
        r"(?i)bearer\s+[\w.-]{20,}",
    ]
]
NAMES = ["Paramasivam Mathesh", "Paramasivam", "Mathesh"]
SYSTEM_TAG = re.compile(r"<(system-reminder|task-notification|local-command-[\w-]+|command-[\w-]+)>.*?</\1>", re.S)
MEMORY_NOTICE = re.compile(r"Claude Code cloud memory is now on for your account\..*?not the app's settings\.\s*", re.S)
GDRIVE_LINK = re.compile(r"https://www\.google\.com/url\?q=https://drive\.google\.com\S+")
FORM_LINK = re.compile(r"https://docs\.google\.com/forms/\S+")


def redact(s: str) -> str:
    s = GDRIVE_LINK.sub("[challenge folder link]", s)
    s = FORM_LINK.sub("[submission form link]", s)
    s = DRIVE_ID.sub("[drive-id]", s)
    s = EMAIL.sub(lambda m: m.group(0) if m.group(0) == "noreply@anthropic.com" else "[email redacted]", s)
    for k in KEYS:
        s = k.sub("[secret redacted]", s)
    for n in NAMES:
        s = re.sub(re.escape(n), "[name redacted]", s, flags=re.I)
    return s


def tool_line(block) -> str:
    name, inp = block.get("name", "?"), block.get("input") or {}
    if name.startswith("mcp__"):
        name = name.split("__")[-1]
    desc = (
        inp.get("description") or inp.get("query") or inp.get("file_path") or inp.get("path") or inp.get("topic") or ""
    )
    if name == "Bash" and not inp.get("description"):
        desc = redact((inp.get("command") or "").strip().splitlines()[0]) if inp.get("command") else ""
    if name in ("Write", "Edit", "Read") and inp.get("file_path"):
        desc = inp["file_path"].replace("/home/user/test/", "")
    return f"- `{name}` {redact(redact(str(desc))[:160])}".rstrip()


seen, events = set(), []
for f in files:
    for line in open(f, encoding="utf-8"):  # noqa: SIM115 - read-only iteration
        d = json.loads(line)
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        uid = d.get("uuid")
        if uid in seen:
            continue
        seen.add(uid)
        events.append(d)
events.sort(key=lambda d: d.get("timestamp", ""))

md = []
turn = 0
pending_tools: list[str] = []


def flush_tools():
    if pending_tools:
        body = "\n".join(pending_tools)
        md.append(f"<details><summary>Actions taken ({len(pending_tools)})</summary>\n\n{body}\n\n</details>\n")
        pending_tools.clear()


for d in events:
    msg = d.get("message", {})
    content = msg.get("content")
    if d["type"] == "user":
        parts = []
        if isinstance(content, str):
            parts.append(content)
        else:
            for b in content or []:
                if b.get("type") == "text":
                    parts.append(b["text"])
                elif b.get("type") == "image":
                    parts.append("[screenshot attached]")
                # tool_result blocks are tool output, not the user's words: skipped
        text = SYSTEM_TAG.sub("", "\n".join(parts)).strip()
        if not text or text.startswith("[Request interrupted") or "Stop hook feedback" in text:
            continue
        if "This session's worker process was restarted" in text:
            continue
        flush_tools()
        turn += 1
        ts = d.get("timestamp", "")[:16].replace("T", " ")
        md.append(
            f"\n---\n\n### Prompt {turn} — {ts} UTC\n\n"
            + "\n".join("> " + ln for ln in redact(text).splitlines())
            + "\n"
        )
    else:
        for b in content or []:
            if b.get("type") == "text" and b.get("text", "").strip():
                flush_tools()
                t = MEMORY_NOTICE.sub("", b["text"]).strip()
                if t:
                    md.append("**Claude:**\n\n" + redact(t) + "\n")
            elif b.get("type") == "tool_use":
                pending_tools.append(tool_line(b))
flush_tools()

header = f"""# AI interaction history — ClassInsight AI

Export of the Claude Code session used to research, build, debug and deploy this project
(generated {datetime.now(timezone.utc):%Y-%m-%d} from the session transcript).

**What is included:** every prompt typed by the developer, every reply from the AI assistant (Claude Code),
and a one-line summary of each action the assistant took (commands run, files written, searches).

**What is excluded / redacted:**
- tool output (command results, file contents, logs) and the assistant's internal reasoning;
- automated system notices injected by the tooling (not typed by the developer);
- personal names, e-mail addresses, Google Drive file IDs and links, and anything shaped like an API key or token.

Recordings were never accessed by the assistant (the dataset folders were not visible), so no recording content
appears here.

Prompts: {turn}
"""
with open(out, "w", encoding="utf-8") as fh:
    fh.write(header + "\n".join(md) + "\n")
print("prompts:", turn, "events:", len(events))
