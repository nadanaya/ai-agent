from __future__ import annotations

import json

import requests

from ai_agent.common.config import get_settings
from ai_agent.common.exceptions import AiAgentExternalServiceError


class OpenRouterLLMClient:
    def __init__(self, *, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    @classmethod
    def from_env(cls) -> "OpenRouterLLMClient":
        settings = get_settings()
        return cls(
            api_key=settings.require_openrouter_api_key(),
            base_url=settings.openrouter_base_url,
            model=settings.openrouter_model,
        )

    def _complete(self, *, system_prompt: str, user_prompt: str) -> str:
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60,
        )
        if response.status_code >= 400:
            raise AiAgentExternalServiceError(
                f"OpenRouter request failed: HTTP {response.status_code}"
            )
        try:
            return response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AiAgentExternalServiceError(
                "OpenRouter response did not contain message content."
            ) from exc

    def complete_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        content = self._complete(system_prompt=system_prompt, user_prompt=user_prompt)
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise AiAgentExternalServiceError(
                "OpenRouter response was not valid JSON."
            ) from exc

    def complete_text(self, *, system_prompt: str, user_prompt: str) -> str:
        return self._complete(system_prompt=system_prompt, user_prompt=user_prompt)
