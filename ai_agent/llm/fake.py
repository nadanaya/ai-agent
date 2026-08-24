from __future__ import annotations

from copy import deepcopy


class FakeLLMClient:
    def __init__(
        self, *, json_response: dict | None = None, text_response: str | None = None
    ) -> None:
        self.json_response = json_response
        self.text_response = text_response

    def complete_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        if self.json_response is not None:
            return deepcopy(self.json_response)
        return {
            "meeting_date": "2026-07-05",
            "core_topic": "회의 요약",
            "summary": "회의 내용을 바탕으로 핵심 논의와 다음 작업을 정리했습니다.",
            "action_items": [
                {
                    "assignee_name": "미정",
                    "task_description": "회의에서 언급된 다음 작업을 정리한다.",
                    "deadline_date": "2026-07-05",
                    "rationale": "회의 대화에서 후속 작업 필요성이 언급되었습니다.",
                },
            ],
        }

    def complete_text(self, *, system_prompt: str, user_prompt: str) -> str:
        if self.text_response is not None:
            return self.text_response
        return ""
