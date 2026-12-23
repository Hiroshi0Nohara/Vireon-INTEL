"""
Retry utilities with exponential backoff + jitter.

Cross-verified against darknet_forum's `retry_with_exponential_backoff`
decorator: on exception, sleep `base * 2**attempt` (with optional jitter) and
retry up to `max_retries`. A reusable decorator and an async equivalent so both
sync and async code paths share one policy.
"""

import asyncio
import functools
import logging
import random
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)


def retry_with_exponential_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    jitter: float = 0.2,
    exceptions: tuple = (Exception,),
):
    """Sync retry decorator (darknet_forum pattern) with exponential backoff."""

    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            attempt = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    attempt += 1
                    if attempt > max_retries:
                        logger.warning("%s failed after %d retries: %s",
                                       func.__name__, max_retries, exc)
                        raise
                    delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
                    delay += random.uniform(0, jitter * delay)
                    logger.debug("retrying %s (attempt %d) in %.2fs",
                                 func.__name__, attempt, delay)
                    time.sleep(delay)
        return wrapper

    return decorator


def retry_async(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    jitter: float = 0.2,
    exceptions: tuple = (Exception,),
):
    """Async retry decorator with exponential backoff."""

    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            attempt = 0
            while True:
                try:
                    return await func(*args, **kwargs)
                except exceptions as exc:
                    attempt += 1
                    if attempt > max_retries:
                        logger.warning("%s failed after %d retries: %s",
                                       func.__name__, max_retries, exc)
                        raise
                    delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
                    delay += random.uniform(0, jitter * delay)
                    logger.debug("retrying %s (attempt %d) in %.2fs",
                                 func.__name__, attempt, delay)
                    await asyncio.sleep(delay)
        return wrapper

    return decorator
