"""Builds the configured LLM provider. Never silently switches to a different provider."""

from __future__ import annotations

import os

from classinsight.ai.llm_provider import AnthropicProvider, LLMProvider
from classinsight.config.settings import Settings
from classinsight.core.exceptions import ProviderNotConfiguredError

PROVIDERS = {"anthropic": "ANTHROPIC_API_KEY"}


def provider_status(settings: Settings) -> tuple[bool, str]:
    """(ready, human-readable status) - used by the UI without exposing secrets."""
    name = settings.llm_provider
    if name == "none":
        return False, "AI assessment is disabled (CLASSINSIGHT_LLM_PROVIDER=none)."
    if name not in PROVIDERS:
        return False, f"Unknown AI provider '{name}'."
    if not os.environ.get(PROVIDERS[name]):
        return False, f"{PROVIDERS[name]} is not set."
    return True, f"{name} · {settings.anthropic_model}"


def get_provider(settings: Settings) -> LLMProvider:
    ready, status = provider_status(settings)
    if not ready:
        raise ProviderNotConfiguredError(
            f"AI assessment is not available: {status} Technical analysis can still run; see README → Configuration."
        )
    return AnthropicProvider(settings)
