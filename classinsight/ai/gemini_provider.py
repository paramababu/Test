"""Google Gemini provider (REST, `generateContent`).

Uses the plain REST API so no extra SDK is needed. The API key is sent in the
`x-goog-api-key` header (never in the URL, so it cannot leak into logs or proxies' access logs).

Privacy note: on Google's *free* (unpaid) Gemini API tier, Google's terms allow submitted
content to be used to improve its products and to be read by human reviewers. Do not send
recordings of identifiable children through a free-tier key unless the data owner has agreed.
"""

from __future__ import annotations

import json
import os

import requests

from classinsight.ai.llm_provider import ContentPart
from classinsight.config.settings import Settings
from classinsight.core.exceptions import AIProviderError, AIResponseError, ProviderNotConfiguredError
from classinsight.models.assessment import AIAssessmentOutput

API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _schema_hint() -> str:
    """The JSON schema, given in the prompt so the model knows the exact shape to return."""
    return json.dumps(AIAssessmentOutput.model_json_schema(), separators=(",", ":"))


class GeminiProvider:
    name = "Google Gemini"

    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self.settings = settings
        self.model = settings.gemini_model
        self.session = session or requests.Session()

    def _parts(self, content: list[ContentPart]) -> list[dict]:
        parts = []
        for c in content:
            if c.kind == "image":
                parts.append({"inlineData": {"mimeType": c.media_type, "data": c.image_b64}})
            else:
                parts.append({"text": c.text or ""})
        return parts

    def generate_json(self, system: str, content: list[ContentPart]) -> str:
        body = {
            "systemInstruction": {
                "parts": [
                    {
                        "text": system + "\n\nReturn ONE JSON object that validates against this JSON "
                        "schema (no markdown, no commentary):\n" + _schema_hint()
                    }
                ]
            },
            "contents": [{"role": "user", "parts": self._parts(content)}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": self.settings.gemini_max_output_tokens,
            },
        }
        headers = {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", ""), "content-type": "application/json"}
        url = f"{API_BASE}/models/{self.model}:generateContent"
        try:
            resp = self.session.post(url, json=body, headers=headers, timeout=self.settings.llm_timeout_s)
        except requests.Timeout as e:
            raise AIProviderError("The AI service timed out. Please retry.") from e
        except requests.RequestException as e:
            raise AIProviderError("Could not reach the AI service.") from e

        if resp.status_code in (401, 403):
            raise ProviderNotConfiguredError("The Gemini API key was rejected.")
        if resp.status_code == 429:
            raise AIProviderError("The Gemini API rate limit or free-tier quota was reached. Please retry later.")
        if resp.status_code == 404:
            raise ProviderNotConfiguredError(f"Gemini model '{self.model}' was not found for this key.")
        if resp.status_code != 200:
            raise AIProviderError(
                f"The AI service returned an error (HTTP {resp.status_code}).", detail=resp.text[:300]
            )
        try:
            data = resp.json()
        except ValueError as e:
            raise AIResponseError("The AI service returned an unreadable response.") from e

        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise AIProviderError("The AI model declined to assess this recording.")
        cands = data.get("candidates") or []
        if not cands:
            raise AIResponseError("The AI returned no answer.")
        cand = cands[0]
        finish = cand.get("finishReason")
        if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
            raise AIProviderError("The AI model declined to assess this recording.")
        if finish == "MAX_TOKENS":
            raise AIResponseError("The AI response was cut off before it finished.")
        self.model = data.get("modelVersion") or self.model
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
        if not text.strip():
            raise AIResponseError("The AI returned an empty response.")
        return text
