from __future__ import annotations

from typing import Protocol


class LLMClient(Protocol):
    def complete_json(self, *, system_prompt: str, user_prompt: str) -> dict: ...

    def complete_text(self, *, system_prompt: str, user_prompt: str) -> str: ...
