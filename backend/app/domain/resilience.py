import asyncio
import json
import logging
import random
import time
from typing import Awaitable, Callable, TypeVar

logger = logging.getLogger("twiggy.resilience")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

T = TypeVar("T")


def log_structured(level: str, event: dict) -> None:
    line = json.dumps(event, default=str)
    if level == "ERROR":
        logger.error(line)
    elif level == "WARN":
        logger.warning(line)
    else:
        logger.info(line)


async def call_with_retry(
    api_name: str,
    fn: Callable[[], Awaitable[T]],
    timeout_s: float = 5.0,
    max_attempts: int = 3,
    base_delay_s: float = 0.4,
    user_id: str | None = None,
) -> T:
    """Execute an async call with timeout, exponential backoff, jitter, and structured logs."""
    last_err: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        start = time.perf_counter()
        try:
            result = await asyncio.wait_for(fn(), timeout=timeout_s)
            latency_ms = int((time.perf_counter() - start) * 1000)
            log_structured(
                "INFO",
                {
                    "event": "API_CALL_OK",
                    "api_name": api_name,
                    "attempt": attempt,
                    "latency_ms": latency_ms,
                    "user_id": user_id,
                },
            )
            return result
        except (asyncio.TimeoutError, TimeoutError, ConnectionError, RuntimeError) as err:
            latency_ms = int((time.perf_counter() - start) * 1000)
            last_err = err
            error_code = type(err).__name__

            if attempt < max_attempts:
                backoff_s = base_delay_s * (2 ** (attempt - 1)) + random.uniform(0.0, 0.1)
                log_structured(
                    "WARN",
                    {
                        "event": "API_RETRY",
                        "api_name": api_name,
                        "attempt": attempt,
                        "latency_ms": latency_ms,
                        "backoff_ms": int(backoff_s * 1000),
                        "error_code": error_code,
                        "user_id": user_id,
                    },
                )
                await asyncio.sleep(backoff_s)
            else:
                log_structured(
                    "ERROR",
                    {
                        "event": "API_FINAL_FAILURE",
                        "api_name": api_name,
                        "attempt": attempt,
                        "latency_ms": latency_ms,
                        "error_code": error_code,
                        "error": str(err),
                        "user_id": user_id,
                    },
                )

    raise last_err if last_err else RuntimeError(f"{api_name} failed after {max_attempts} attempts")