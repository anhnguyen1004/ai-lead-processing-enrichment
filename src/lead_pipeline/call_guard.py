"""FR-14 call throttle and circuit breaker around an ``AIClient``, scoped to one run."""

import time
from collections.abc import Callable

from lead_pipeline.ai_client import AIClient


class CallGuard:
    """Spaces out model calls and remembers whether further calls are pointless.

    It never waits for recovery: once open it stays open, and a later run picks up the
    blocked records.
    """

    def __init__(
        self,
        client: AIClient,
        *,
        interval_seconds: float,
        rate_limit_trip_after: int,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._interval = interval_seconds
        self._trip_after = rate_limit_trip_after
        self._sleep = sleep
        self._clock = clock
        self._last_call: float | None = None
        self._rate_limited_in_a_row = 0
        self.open_reason = ""
        self.blocked_records = 0

    def complete_json(self, prompt: str, *, prompt_version: str) -> str:
        if self._last_call is not None:
            wait = self._last_call + self._interval - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._clock()
        return self._client.complete_json(prompt, prompt_version=prompt_version)

    def trip(self, reason: str) -> None:
        self.open_reason = reason

    def observe(self, ai_error: str) -> None:
        """Take the final ``ai_error`` of a record that called the model."""
        if not ai_error.startswith("rate_limit:"):
            self._rate_limited_in_a_row = 0
            return
        self._rate_limited_in_a_row += 1
        if self._rate_limited_in_a_row >= self._trip_after:
            self.trip("rate_limit")
