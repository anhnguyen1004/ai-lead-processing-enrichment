"""Provider-agnostic LLM client interface (FR-08). Adapters wrap one provider SDK each."""

import os
from typing import Any, Protocol

from lead_pipeline.config import ConfigError


class AIClient(Protocol):
    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        """Return raw model response text (expected JSON). Validated in enrich."""
        ...


def call_error_category(exc: Exception) -> str:
    """``auth_error``, ``rate_limit``, ``timeout`` or ``call_error``, for any provider SDK."""
    status = getattr(exc, "status_code", None)
    if status in (401, 403):
        return "auth_error"
    if status == 429:
        return "rate_limit"
    if isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__:
        return "timeout"
    return "call_error"


class StubAIClient:
    """Offline stand-in used for tests and when AI enrichment is disabled."""

    def __init__(self, response: str = "{}") -> None:
        self.response = response

    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        return self.response


class ClaudeClient:
    """Anthropic adapter. SDK retries are off so the bounded retry in enrich stays visible."""

    def __init__(self, model: str, *, timeout_seconds: float, max_output_tokens: int) -> None:
        import anthropic

        self._client = anthropic.Anthropic(timeout=timeout_seconds, max_retries=0)
        self._model = model
        self._max_output_tokens = max_output_tokens

    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        message = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_output_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in message.content if block.type == "text")


def ai_enabled(cfg: dict[str, Any]) -> bool:
    """The ENABLE_AI_ENRICHMENT env var, when set, overrides ``ai.enabled``."""
    override = os.environ.get("ENABLE_AI_ENRICHMENT")
    if override is not None:
        return override.strip().lower() in {"1", "true", "yes"}
    return bool(cfg["ai"]["enabled"])


def build_client(cfg: dict[str, Any]) -> AIClient | None:
    """Return the configured provider client, or None when AI enrichment is disabled.

    Raises:
        ConfigError: Unknown provider, or the provider's credentials are missing.
    """
    if not ai_enabled(cfg):
        return None
    ai = cfg["ai"]
    if ai["provider"] != "anthropic":
        raise ConfigError(f"unsupported ai.provider {ai['provider']!r}")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise ConfigError("ANTHROPIC_API_KEY is not set (see .env.example)")
    return ClaudeClient(
        ai["model"],
        timeout_seconds=ai["timeout_seconds"],
        max_output_tokens=ai["max_output_tokens"],
    )
