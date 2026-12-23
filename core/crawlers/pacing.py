"""
Anti-bot pacing budget (cross-verified against midnight_sea's token-bucket
Budget and dread-scraper's randomized sleeps).

midnight_sea's proven technique: a connection budget with an adaptive delay
window. Every request consumes a connection; when the budget is exhausted a new
budget is calculated with a randomized delay in [min_delay, budget_delay] and a
fresh connection count. The delay drawn per request is random within the window,
so requests are not machine-gun regular (which is what anti-bot systems flag).

This is the unified pacing layer used by our crawler engines and the Dread
scraper, replacing fixed-interval sleeps.
"""

import asyncio
import logging
import random
import time
from typing import Optional

logger = logging.getLogger(__name__)


class AdaptivePacer:
    """Token-bucket-ish adaptive pacer (midnight_sea Budget semantics)."""

    def __init__(self, min_delay: float = 1.0, max_delay: float = 5.0,
                 max_connections: int = 5, jitter: float = 0.3):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_connections = max_connections
        self.jitter = jitter
        self._delay = max_delay
        self._connections = 0
        self._last_request_at = 0.0

    def _new_budget(self):
        # midnight_sea: delay drawn uniformly within the window.
        self._delay = random.uniform(self.min_delay, self.max_delay)
        self._connections = self.max_connections

    def _consume(self):
        if self._connections < 1:
            self._new_budget()
        self._connections -= 1

    def next_delay(self) -> float:
        """Compute the delay to sleep before the next request (with jitter)."""
        self._consume()
        base = random.uniform(self.min_delay, self._delay)
        # Add small gaussian jitter to avoid exact repetition.
        jitter = random.gauss(0, self.jitter)
        return max(self.min_delay * 0.5, base + jitter)

    async def pace(self):
        delay = self.next_delay()
        await asyncio.sleep(delay)
        return delay

    def pace_sync(self) -> float:
        delay = self.next_delay()
        time.sleep(delay)
        return delay

    def elapsed_since(self) -> float:
        now = time.monotonic()
        el = now - self._last_request_at if self._last_request_at else 0.0
        self._last_request_at = now
        return el


# convenience singleton
_default_pacer = AdaptivePacer()


def get_pacer(min_delay: Optional[float] = None, max_delay: Optional[float] = None,
              max_connections: Optional[int] = None) -> AdaptivePacer:
    if min_delay is None and max_delay is None and max_connections is None:
        return _default_pacer
    return AdaptivePacer(
        min_delay=min_delay if min_delay is not None else _default_pacer.min_delay,
        max_delay=max_delay if max_delay is not None else _default_pacer.max_delay,
        max_connections=max_connections if max_connections is not None
        else _default_pacer.max_connections)
