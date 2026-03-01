"""
Flash Navigator — Resilient Retry Decorator
============================================
Provides an exponential-backoff retry wrapper targeting transient Google API
errors (rate limits, timeouts, internal server errors).  Uses the *tenacity*
library for battle-tested retry logic.

Usage:
    @with_retry()
    async def call_gemini(...): ...

    @with_retry(max_attempts=5, base_delay=2.0)
    async def call_stt(...): ...
"""

from __future__ import annotations

import logging
from functools import wraps
from typing import Any, Callable, TypeVar

from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

logger = logging.getLogger("flash_navigator.retry")

# ── Transient exception types we retry on ────────────────────────────────
# These cover the most common Google API SDK errors.
_TRANSIENT_EXCEPTIONS: tuple[type[BaseException], ...] = (
    TimeoutError,
    ConnectionError,
)

# Attempt to import Google-specific exceptions so we retry on those too.
try:
    from google.api_core.exceptions import (
        ResourceExhausted,
        DeadlineExceeded,
        ServiceUnavailable,
        InternalServerError,
        TooManyRequests,
    )
    _TRANSIENT_EXCEPTIONS += (
        ResourceExhausted,
        DeadlineExceeded,
        ServiceUnavailable,
        InternalServerError,
        TooManyRequests,
    )
except ImportError:
    pass  # google-api-core not installed; we still retry on builtins

F = TypeVar("F", bound=Callable[..., Any])


def with_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
) -> Callable[[F], F]:
    """Decorator factory: wraps an async function with exponential backoff.

    Args:
        max_attempts: Total number of attempts (including the first call).
        base_delay:   Minimum wait in seconds before the first retry.
        max_delay:    Cap on the exponential backoff wait time.

    Returns:
        A decorator that adds retry behaviour to the wrapped function.
    """

    def decorator(func: F) -> F:
        @retry(
            retry=retry_if_exception_type(_TRANSIENT_EXCEPTIONS),
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=base_delay, max=max_delay),
            before_sleep=before_sleep_log(logger, logging.WARNING),
            reraise=True,  # after exhausting retries, raise the last exception
        )
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


def log_retry_attempt(retry_state: RetryCallState) -> None:
    """Utility callback for custom logging on each retry attempt."""
    logger.warning(
        "Retry attempt %d/%d for %s — last error: %s",
        retry_state.attempt_number,
        retry_state.retry_object.stop.max_attempt_number,  # type: ignore[union-attr]
        retry_state.fn.__name__ if retry_state.fn else "unknown",
        retry_state.outcome.exception() if retry_state.outcome else "N/A",
    )
