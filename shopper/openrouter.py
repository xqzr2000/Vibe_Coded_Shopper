from __future__ import annotations

import os
from dataclasses import dataclass

import requests


OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterError(RuntimeError):
    """Raised when OpenRouter cannot return a usable completion."""


@dataclass(frozen=True)
class OpenRouterClient:
    api_key: str
    model: str = "openrouter/free"
    timeout_seconds: int = 60

    @classmethod
    def from_env(cls) -> "OpenRouterClient":
        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise OpenRouterError(
                "OPENROUTER_API_KEY is not set. Copy .env.example to .env "
                "or export the variable in your Codespace terminal."
            )
        return cls(
            api_key=api_key,
            model=os.getenv("OPENROUTER_MODEL", "openrouter/free").strip()
            or "openrouter/free",
        )

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
    ) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": "Shopper Agent",
        }
        payload = {
            "model": model or self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
        }

        try:
            response = requests.post(
                OPENROUTER_CHAT_URL,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise OpenRouterError(f"Could not reach OpenRouter: {exc}") from exc

        if not response.ok:
            detail = response.text[:500].strip()
            raise OpenRouterError(
                f"OpenRouter returned HTTP {response.status_code}: {detail or 'no details'}"
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise OpenRouterError("OpenRouter returned an unexpected response shape.") from exc

        if not isinstance(content, str) or not content.strip():
            raise OpenRouterError("OpenRouter returned an empty response.")
        return content.strip()
