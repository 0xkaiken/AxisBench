"""Server-side LLM access for AI-assisted reporting (Phase 5).

One organisation key lives on the server (``ANTHROPIC_API_KEY`` or any
credential the Anthropic SDK resolves); users never see it. Every call goes
through :func:`complete_json`, which returns the parsed JSON body plus the
token usage and its dollar cost so the caller can charge the credit ledger.

Configuration (environment):

- ``MATERIALSCOPE_LLM_ENABLED``: master switch, off by default (the launch
  month ships without AI features).
- ``MATERIALSCOPE_LLM_MODEL``: default ``claude-opus-5-5``.
- ``MATERIALSCOPE_LLM_EFFORT``: ``low`` | ``medium`` | ``high`` (default
  ``medium``; grounded drafting of a short section does not need more).
- ``MATERIALSCOPE_LLM_MAX_OUTPUT_TOKENS``: per-request ceiling, default 8000
  (thinking tokens count toward it).
- ``MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD``: organisation-wide monthly spend
  cap across all users; 0 or unset means no cap.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

DEFAULT_MODEL = "claude-opus-5-5"

# USD per million tokens (input, output). Cache writes bill at 1.25x input,
# cache reads at 0.1x input. Unknown models are charged at the most
# expensive known rate so the ledger never under-charges.
MODEL_PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-fable-5-1": (10.00, 50.00),
}
_FALLBACK_PRICE = max(MODEL_PRICES_PER_MTOK.values())


class LLMUnavailable(Exception):
    """AI features are switched off or the provider could not be reached."""


class LLMRefused(Exception):
    """The model declined the request (``stop_reason == "refusal"``)."""


@dataclass
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0


@dataclass
class LLMResult:
    data: dict[str, Any]
    model: str
    usage: LLMUsage
    cost_usd: float
    request_id: str = ""
    stop_reason: str = ""
    raw_text: str = field(default="", repr=False)


def price_for(model: str) -> tuple[float, float]:
    return MODEL_PRICES_PER_MTOK.get(model, _FALLBACK_PRICE)


def cost_usd(model: str, usage: LLMUsage) -> float:
    price_in, price_out = price_for(model)
    total = (
        usage.input_tokens * price_in
        + usage.cache_write_tokens * price_in * 1.25
        + usage.cache_read_tokens * price_in * 0.10
        + usage.output_tokens * price_out
    ) / 1_000_000
    return round(total, 6)


def estimate_max_cost_usd(model: str, prompt_chars: int, max_output_tokens: int) -> float:
    """Upper-bound cost of one request, checked against the credit balance
    before calling. ~3 characters per token over-estimates English prose."""
    price_in, price_out = price_for(model)
    return round((prompt_chars / 3 * price_in + max_output_tokens * price_out) / 1_000_000, 6)


def llm_enabled() -> bool:
    return str(os.getenv("MATERIALSCOPE_LLM_ENABLED", "")).strip().lower() in {"1", "true", "yes", "on"}


def configured_model() -> str:
    return str(os.getenv("MATERIALSCOPE_LLM_MODEL") or DEFAULT_MODEL).strip()


def max_output_tokens() -> int:
    try:
        return max(1024, int(os.getenv("MATERIALSCOPE_LLM_MAX_OUTPUT_TOKENS") or 8000))
    except ValueError:
        return 8000


def monthly_budget_usd() -> float:
    try:
        return max(0.0, float(os.getenv("MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD") or 0))
    except ValueError:
        return 0.0


class LLMClient(Protocol):
    def complete_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int
    ) -> LLMResult: ...


class AnthropicLLMClient:
    """Claude via the official SDK, JSON-constrained output, refusal fallback."""

    def __init__(self, model: str | None = None, effort: str | None = None) -> None:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise LLMUnavailable("The anthropic package is not installed.") from exc
        self._anthropic = anthropic
        self._client = anthropic.Anthropic()
        self.model = model or configured_model()
        self.effort = (effort or os.getenv("MATERIALSCOPE_LLM_EFFORT") or "medium").strip()

    def complete_json(
        self, *, system: str, user: str, schema: dict[str, Any], max_tokens: int
    ) -> LLMResult:
        anthropic = self._anthropic
        try:
            # Server-side fallbacks re-run a policy-declined request on a
            # fallback model inside the same call; billing follows the model
            # that actually served, which ``response.model`` reports.
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                thinking={"type": "adaptive"},
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except anthropic.RateLimitError as exc:
            raise LLMUnavailable("The AI provider is rate limiting requests; try again shortly.") from exc
        except anthropic.AuthenticationError as exc:
            raise LLMUnavailable("The server's AI credentials were rejected.") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise LLMUnavailable("The AI provider is temporarily unavailable.") from exc
            raise LLMUnavailable(f"The AI request was rejected: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailable("The AI provider could not be reached.") from exc

        usage = LLMUsage(
            input_tokens=int(getattr(response.usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(response.usage, "output_tokens", 0) or 0),
            cache_write_tokens=int(getattr(response.usage, "cache_creation_input_tokens", 0) or 0),
            cache_read_tokens=int(getattr(response.usage, "cache_read_input_tokens", 0) or 0),
        )
        served_model = str(getattr(response, "model", "") or self.model)
        result = LLMResult(
            data={},
            model=served_model,
            usage=usage,
            cost_usd=cost_usd(served_model, usage),
            request_id=str(getattr(response, "_request_id", "") or ""),
            stop_reason=str(response.stop_reason or ""),
        )
        if response.stop_reason == "refusal":
            raise LLMRefused(result)
        text = next((block.text for block in response.content if block.type == "text"), "")
        result.raw_text = text
        try:
            result.data = json.loads(text) if text else {}
        except json.JSONDecodeError:
            result.data = {}
        return result


_override: LLMClient | None = None


def set_llm_client_for_tests(client: LLMClient | None) -> None:
    """Inject a fake client (tests only); ``None`` restores the real one."""
    global _override
    _override = client


def get_llm_client() -> LLMClient:
    """The configured client; the master switch applies to fakes too."""
    if not llm_enabled():
        raise LLMUnavailable("AI-assisted reporting is not enabled yet.")
    if _override is not None:
        return _override
    return AnthropicLLMClient()
