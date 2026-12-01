"""Builds the configured LLM provider. Never silently switches to a different provider."""

from __future__ import annotations

import os

from classinsight.ai.gemini_provider import GeminiProvider
from classinsight.ai.llm_provider import AnthropicProvider, LLMProvider
from classinsight.config.settings import Settings
from classinsight.core.exceptions import ClassInsightError, ProviderNotConfiguredError

PROVIDERS = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}


def resolve_provider(settings: Settings) -> str:
    """'auto' picks the provider whose API key is configured (Anthropic first, then Gemini).
    An explicit provider setting is always respected - there is no fallback between providers."""
    if settings.llm_provider != "auto":
        return settings.llm_provider
    for name, env in PROVIDERS.items():
        if os.environ.get(env):
            return name
    return "auto"


def _model(name: str, settings: Settings) -> str:
    return settings.gemini_model if name == "gemini" else settings.anthropic_model


def provider_status(settings: Settings) -> tuple[bool, str]:
    """(ready, human-readable status) - used by the UI without exposing secrets."""
    name = resolve_provider(settings)
    if name == "auto":
        return False, "No AI key is set (ANTHROPIC_API_KEY or GEMINI_API_KEY)."
    if name == "none":
        return False, "AI assessment is disabled (CLASSINSIGHT_LLM_PROVIDER=none)."
    if name not in PROVIDERS:
        return False, f"Unknown AI provider '{name}'."
    if not os.environ.get(PROVIDERS[name]):
        return False, f"{PROVIDERS[name]} is not set."
    return True, f"{name} · {_model(name, settings)}"


CHOICES = {"anthropic": "Anthropic Claude", "gemini": "Google Gemini"}


def build_provider(settings: Settings, choice: str, api_key: str | None = None) -> LLMProvider:
    """Provider for one run, chosen in the UI. `choice` is "server" (the host's configuration) or a
    provider name. A key typed by the user is used only for this instance - never stored or logged.
    If the chosen provider has no key, this raises; it never falls back to a different provider."""
    if choice == "server":
        return get_provider(settings)
    if choice not in CHOICES:
        raise ProviderNotConfiguredError(f"Unknown AI provider '{choice}'.")
    key = (api_key or "").strip() or os.environ.get(PROVIDERS[choice], "")
    if not key:
        raise ProviderNotConfiguredError(
            f"Enter an {CHOICES[choice]} API key to run the AI assessment."
            if choice == "anthropic"
            else f"Enter a {CHOICES[choice]} API key to run the AI assessment."
        )
    if choice == "gemini":
        return GeminiProvider(settings, api_key=key)
    return AnthropicProvider(settings, api_key=key)


def check_provider(settings: Settings, choice: str, api_key: str | None = None) -> tuple[bool, str]:
    """Validate a provider + key without spending tokens. Returns (ok, message safe to display)."""
    try:
        provider = build_provider(settings, choice, api_key)
        model = provider.verify()
    except ClassInsightError as e:
        return False, e.user_message
    return True, f"Key works · {provider.name} · {model}"


def get_provider(settings: Settings) -> LLMProvider:
    ready, status = provider_status(settings)
    if not ready:
        raise ProviderNotConfiguredError(
            f"AI assessment is not available: {status} Technical analysis can still run; see README → Configuration."
        )
    if resolve_provider(settings) == "gemini":
        return GeminiProvider(settings)
    return AnthropicProvider(settings)
