"""LLM provider interface and the Anthropic (Claude) implementation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from classinsight.config.settings import Settings
from classinsight.core.exceptions import AIProviderError, AIResponseError, ProviderNotConfiguredError
from classinsight.core.logging import get_logger
from classinsight.models.assessment import AIAssessmentOutput

log = get_logger(__name__)


@dataclass
class ContentPart:
    """Provider-neutral message content."""

    kind: Literal["text", "image"]
    text: str | None = None
    image_b64: str | None = None
    media_type: str = "image/jpeg"


class LLMProvider(Protocol):
    name: str
    model: str

    def generate_json(self, system: str, content: list[ContentPart]) -> str:
        """Return the model's raw JSON text. Raise AIProviderError on transport/service problems."""

    def verify(self) -> str:
        """Check credentials/model without spending tokens; return the model's display name."""


class AnthropicProvider:
    """Claude via the official SDK: adaptive thinking, structured JSON output, and the
    server-side refusal fallback. Images are sent as base64; nothing is stored by this app."""

    name = "Anthropic"

    def __init__(self, settings: Settings, client=None, api_key: str | None = None):
        """`api_key` overrides ANTHROPIC_API_KEY for this provider instance only (a user-supplied key)."""
        self.settings = settings
        self.model = settings.anthropic_model
        if client is None:
            import anthropic

            kwargs = {"api_key": api_key} if api_key else {}
            client = anthropic.Anthropic(timeout=settings.llm_timeout_s, max_retries=2, **kwargs)
        self.client = client

    def verify(self) -> str:
        """Cheap, free check that the key works and the model is available (Models API, no tokens used)."""
        import anthropic

        try:
            info = self.client.models.retrieve(self.model, timeout=20)
        except anthropic.AuthenticationError as e:
            raise ProviderNotConfiguredError("The Anthropic API key was rejected.") from e
        except anthropic.PermissionDeniedError as e:
            raise ProviderNotConfiguredError("This Anthropic key is not allowed to use the model.") from e
        except anthropic.NotFoundError as e:
            raise ProviderNotConfiguredError(f"Model '{self.model}' is not available for this key.") from e
        except anthropic.APIConnectionError as e:
            raise AIProviderError("Could not reach the Anthropic API.") from e
        except anthropic.APIStatusError as e:
            raise AIProviderError(f"The Anthropic API returned HTTP {e.status_code}.") from e
        return getattr(info, "display_name", None) or self.model

    def _content(self, content: list[ContentPart]) -> list[dict]:
        out = []
        for c in content:
            if c.kind == "image":
                out.append(
                    {"type": "image", "source": {"type": "base64", "media_type": c.media_type, "data": c.image_b64}}
                )
            else:
                out.append({"type": "text", "text": c.text or ""})
        return out

    def generate_json(self, system: str, content: list[ContentPart]) -> str:
        import anthropic

        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=self.settings.llm_max_tokens,
                system=system,
                thinking={"type": "adaptive"},
                output_config={
                    "effort": self.settings.llm_effort,
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(AIAssessmentOutput)},
                },
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[{"role": "user", "content": self._content(content)}],
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as e:
            raise ProviderNotConfiguredError("The Anthropic API key was rejected.") from e
        except anthropic.RateLimitError as e:
            raise AIProviderError("The AI service is rate-limited right now. Please retry in a minute.") from e
        except anthropic.APITimeoutError as e:
            raise AIProviderError("The AI service timed out. Please retry.") from e
        except anthropic.APIConnectionError as e:
            raise AIProviderError("Could not reach the AI service.") from e
        except anthropic.APIStatusError as e:
            raise AIProviderError(
                f"The AI service returned an error (HTTP {e.status_code}).", detail=str(e)[:300]
            ) from e

        if msg.stop_reason == "refusal":
            raise AIProviderError("The AI model declined to assess this recording.")
        if msg.stop_reason == "max_tokens":
            raise AIResponseError("The AI response was cut off before it finished.")
        self.model = getattr(msg, "model", self.model)
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        if not text.strip():
            raise AIResponseError("The AI returned an empty response.")
        return text
