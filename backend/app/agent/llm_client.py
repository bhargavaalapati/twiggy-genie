import asyncio
import copy
import json
import random
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings
from app.domain.resilience import log_structured


@dataclass
class ProviderSpec:
    name: str
    url: str
    api_key: str
    model: str
    input_cost_per_1m: float
    output_cost_per_1m: float
    extra_headers: dict[str, str] = field(default_factory=dict)


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[dict[str, Any]]
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    latency_ms: int


def _is_valid_key(key: str | None) -> bool:
    k = (key or "").strip()
    return bool(k) and not k.lower().startswith("your-") and not k.lower().startswith("change-me")


def get_configured_providers() -> list[ProviderSpec]:
    providers: list[ProviderSpec] = []
    if _is_valid_key(settings.gemini_api_key):
        providers.append(
            ProviderSpec(
                name="gemini",
                url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                api_key=settings.gemini_api_key.strip(),
                model="gemini-2.5-flash",
                input_cost_per_1m=0.15,
                output_cost_per_1m=0.60,
            )
        )
        providers.append(
            ProviderSpec(
                name="gemini-lite",
                url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                api_key=settings.gemini_api_key.strip(),
                model="gemini-2.5-flash-lite",
                input_cost_per_1m=0.10,
                output_cost_per_1m=0.40,
            )
        )
    if _is_valid_key(settings.groq_api_key):
        providers.append(
            ProviderSpec(
                name="groq",
                url="https://api.groq.com/openai/v1/chat/completions",
                api_key=settings.groq_api_key.strip(),
                model="openai/gpt-oss-120b",
                input_cost_per_1m=0.33,
                output_cost_per_1m=0.71,
            )
        )
    if _is_valid_key(settings.openrouter_api_key):
        providers.append(
            ProviderSpec(
                name="openrouter",
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key=settings.openrouter_api_key.strip(),
                model="openrouter/free",
                input_cost_per_1m=0.0,
                output_cost_per_1m=0.0,
                extra_headers={"HTTP-Referer": settings.frontend_url, "X-Title": "Twiggy Genie"},
            )
        )
    return providers


def _normalize_tool_calls(raw_calls: list[dict] | None) -> list[dict[str, Any]]:
    normalized = []
    for call in raw_calls or []:
        fn = call.get("function") or {}
        call_id = call.get("id") or f"call_{uuid.uuid4().hex[:10]}"
        raw_args = fn.get("arguments", "{}")
        entry: dict[str, Any] = {
            "id": call_id,
            "name": fn.get("name", ""),
            "arguments_raw": raw_args if isinstance(raw_args, str) else json.dumps(raw_args),
        }
        # Preserve Gemini thought_signature / extra_content verbatim for replay
        if "extra_content" in call:
            entry["extra_content"] = call["extra_content"]
        normalized.append(entry)
    return normalized


def _prepare_messages_for_provider(messages: list[dict[str, Any]], provider_name: str) -> list[dict[str, Any]]:
    """Keep extra_content for Gemini; strip provider-specific fields when failing over."""
    prepared = []
    for msg in messages:
        m = copy.deepcopy(msg)
        if m.get("role") == "assistant" and m.get("tool_calls"):
            if not m.get("content"):
                m["content"] = None
            if not provider_name.startswith("gemini"):
                for tc in m["tool_calls"]:
                    tc.pop("extra_content", None)
        prepared.append(m)
    return prepared


class MultiProviderLLMClient:
    """Calls Gemini primary and automatically fails over to Groq -> OpenRouter on timeouts/429/5xx."""

    def __init__(self, timeout_s: float = 20.0, max_attempts_per_provider: int = 2):
        self.timeout_s = timeout_s
        self.max_attempts_per_provider = max_attempts_per_provider

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        user_id: str | None = None,
    ) -> LLMResponse:
        providers = get_configured_providers()
        if not providers:
            raise RuntimeError("No valid LLM API keys configured. Set GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY.")

        last_err: Exception | None = None

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            has_unsigned_tool_call = any(
                m.get("role") == "assistant"
                and any("extra_content" not in tc for tc in (m.get("tool_calls") or []))
                for m in messages
            )
            for spec in providers:
                if spec.name == "gemini" and has_unsigned_tool_call:
                    continue
                for attempt in range(1, self.max_attempts_per_provider + 1):
                    start = time.perf_counter()
                    payload: dict[str, Any] = {
                        "model": spec.model,
                        "messages": _prepare_messages_for_provider(messages, spec.name),
                        "temperature": temperature,
                    }
                    if tools:
                        payload["tools"] = tools
                        payload["tool_choice"] = "auto"

                    headers = {
                        "Authorization": f"Bearer {spec.api_key}",
                        "Content-Type": "application/json",
                        **spec.extra_headers,
                    }

                    try:
                        res = await client.post(spec.url, headers=headers, json=payload)
                        latency_ms = int((time.perf_counter() - start) * 1000)

                        if res.status_code >= 400:
                            body_snippet = res.text[:350]
                            err_msg = f"HTTP {res.status_code}: {body_snippet}"
                            log_structured(
                                "WARN",
                                {
                                    "event": "LLM_HTTP_ERROR",
                                    "api_name": f"llm:{spec.name}",
                                    "attempt": attempt,
                                    "latency_ms": latency_ms,
                                    "status_code": res.status_code,
                                    "error": body_snippet,
                                    "user_id": user_id,
                                },
                            )
                            last_err = RuntimeError(err_msg)
                            # Retry only transient status codes; fail over immediately on 400/401/403
                            if res.status_code in (429, 500, 502, 503, 504) and attempt < self.max_attempts_per_provider:
                                await asyncio.sleep(0.5 * (2 ** (attempt - 1)) + random.uniform(0.0, 0.15))
                                continue
                            break  # Move to next fallback provider

                        data = res.json()
                        msg = data["choices"][0]["message"]
                        usage = data.get("usage") or {}
                        p_tok = int(usage.get("prompt_tokens") or 0)
                        c_tok = int(usage.get("completion_tokens") or 0)
                        cost = (p_tok / 1_000_000) * spec.input_cost_per_1m + (
                            c_tok / 1_000_000
                        ) * spec.output_cost_per_1m

                        log_structured(
                            "INFO",
                            {
                                "event": "LLM_CALL_OK",
                                "api_name": f"llm:{spec.name}",
                                "model": spec.model,
                                "attempt": attempt,
                                "latency_ms": latency_ms,
                                "tokens": p_tok + c_tok,
                                "user_id": user_id,
                            },
                        )

                        return LLMResponse(
                            content=(msg.get("content") or "").strip(),
                            tool_calls=_normalize_tool_calls(msg.get("tool_calls")),
                            provider=spec.name,
                            model=spec.model,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            estimated_cost_usd=round(cost, 6),
                            latency_ms=latency_ms,
                        )

                    except (httpx.TimeoutException, httpx.HTTPError, KeyError) as err:
                        latency_ms = int((time.perf_counter() - start) * 1000)
                        last_err = err
                        log_structured(
                            "WARN",
                            {
                                "event": "LLM_RETRY_OR_FAILOVER",
                                "api_name": f"llm:{spec.name}",
                                "attempt": attempt,
                                "latency_ms": latency_ms,
                                "error_code": type(err).__name__,
                                "error": str(err)[:200],
                                "user_id": user_id,
                            },
                        )
                        if attempt < self.max_attempts_per_provider:
                            await asyncio.sleep(0.5 * (2 ** (attempt - 1)) + random.uniform(0.0, 0.15))

        raise TimeoutError(f"All LLM providers failed. Last error: {last_err}")