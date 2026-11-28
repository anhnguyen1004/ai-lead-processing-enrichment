"""Provider-agnostic LLM client interface (FR-08). Provider to be chosen later."""

from typing import Protocol


class AIClient(Protocol):
    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        """Return raw model response text (expected JSON). Validated in enrich."""
        ...


class StubAIClient:
    """Offline stand-in used for tests and when AI enrichment is disabled."""

    def __init__(self, response: str = "{}") -> None:
        self.response = response

    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        return self.response
