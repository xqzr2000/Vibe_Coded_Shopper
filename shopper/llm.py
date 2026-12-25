"""OpenAI-compatible chat client for the Shopper's model providers.

FreeInference is the main provider. Z.ai is the backup, and you switch to it
yourself by setting SHOPPER_PROVIDER=zai. Both serve the same GLM model, so
the agents' prompts and parsing stay the same on either one.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

import requests


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    base_url: str
    key_env: str
    default_model: str
    key_hint: str
    quota_notice: str


PROVIDERS: dict[str, Provider] = {
    "freeinference": Provider(
        name="freeinference",
        label="FreeInference",
        base_url="https://freeinference.org/v1",
        key_env="FREEINFERENCE_API_KEY",
        default_model="glm-5.3-flash",
        key_hint="hyi-...",
        quota_notice=(
            "FreeInference's daily quota is used up, so it will refuse calls "
            "until it resets at 00:00 UTC. To keep chatting now, switch to the "
            "Z.ai backup: set SHOPPER_PROVIDER=zai (and ZAI_API_KEY) in .env, "
            "then restart python shop.py."
        ),
    ),
    "zai": Provider(
        name="zai",
        label="Z.ai",
        base_url="https://api.z.ai/api/paas/v4",
        key_env="ZAI_API_KEY",
        default_model="glm-5.3-flash",
        key_hint="your Z.ai API key",
        quota_notice=(
            "Z.ai refused the call because of a rate limit or an account "
            "balance or quota limit. Check your Z.ai account, or set "
            "SHOPPER_PROVIDER=freeinference to go back to FreeInference."
        ),
    ),
}

DEFAULT_PROVIDER = "freeinference"

# USD per million tokens (input, output), for run-log cost estimates.
# Z.ai's pricing page lists glm-5.3-flash at these rates. FreeInference is free,
# but its daily quota is metered at each model's rate, so the same numbers
# show how much of that quota a run used.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "glm-5.3-flash": (0.15, 0.50),
}
PRICE_SOURCE = "Z.ai pricing page (docs.z.ai/guides/overview/pricing)"

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class LLMError(RuntimeError):
    """Raised when the model provider cannot return a usable completion."""


class QuotaExceededError(LLMError):
    """Raised on HTTP 429: the provider's quota or rate limit is spent.

    The group chat shows this once as a notice instead of letting every agent
    fail on its own, so the user can decide whether to switch providers.
    """


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def get_provider(name: str | None = None) -> Provider:
    key = (name or _env("SHOPPER_PROVIDER") or DEFAULT_PROVIDER).lower()
    try:
        return PROVIDERS[key]
    except KeyError as exc:
        choices = ", ".join(sorted(PROVIDERS))
        raise LLMError(
            f"SHOPPER_PROVIDER={key!r} is not supported. Use one of: {choices}."
        ) from exc


@dataclass(frozen=True)
class LLMClient:
    provider: Provider
    api_key: str
    model: str
    base_url: str
    reasoning_effort: str | None = None
    timeout_seconds: int = 120

    @classmethod
    def from_env(cls) -> "LLMClient":
        provider = get_provider()
        api_key = _env(provider.key_env)
        if not api_key:
            raise LLMError(
                f"{provider.key_env} is not set for {provider.label}. Copy "
                ".env.example to .env and fill it in, or add it as a "
                "Codespaces secret. See docs/freeinference-runbook.md."
            )
        return cls(
            provider=provider,
            api_key=api_key,
            model=_env("SHOPPER_MODEL") or provider.default_model,
            base_url=(_env("SHOPPER_BASE_URL") or provider.base_url).rstrip("/"),
            reasoning_effort=_env("SHOPPER_REASONING_EFFORT") or None,
        )

    def pydantic_model(self, model: str | None = None):
        """The same provider and model as a Pydantic AI model, for agent loops."""
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider

        return OpenAIChatModel(
            model or self.model,
            provider=OpenAICompatibleProvider(
                self.provider.name, base_url=self.base_url, api_key=self.api_key
            ),
        )

    def pydantic_settings(self) -> dict[str, object] | None:
        if self.reasoning_effort:
            return {"openai_reasoning_effort": self.reasoning_effort}
        return None

    def prices(self, model: str | None = None) -> tuple[float, float]:
        return MODEL_PRICES.get(model or self.model, (0.0, 0.0))

    @property
    def chat_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
    ) -> str:
        label = self.provider.label
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, object] = {
            "model": model or self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort

        try:
            response = requests.post(
                self.chat_url,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise LLMError(f"Could not reach {label}: {exc}") from exc

        if response.status_code == 429:
            raise QuotaExceededError(self.provider.quota_notice)

        if not response.ok:
            detail = response.text[:500].strip()
            raise LLMError(
                f"{label} returned HTTP {response.status_code}: {detail or 'no details'}"
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{label} returned an unexpected response shape.") from exc

        if not isinstance(content, str):
            content = ""
        # GLM always reasons. Providers normally return the reasoning in a
        # separate field, but drop any <think> block that lands in the text.
        content = _THINK_BLOCK.sub("", content).strip()
        if not content:
            raise LLMError(f"{label} returned an empty response.")
        return content
