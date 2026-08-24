from __future__ import annotations

import json

from pydantic import ValidationError

from ai_agent.common.config import get_settings
from ai_agent.common.privacy import replace_sensitive_names
from ai_agent.common.result import failed, partial, success
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.llm.client import LLMClient
from ai_agent.llm.openrouter import OpenRouterLLMClient
from ai_agent.reporting.pdf import export_markdown_pdf
from ai_agent.reporting.report import build_fallback_report
from ai_agent.reporting.schemas import ReportingInput


REPORT_SYSTEM_PROMPT = """
너는 프로젝트 종료 보고서 에이전트다.
DB에서 가져온 project_data만 근거로 한국어 Markdown 보고서를 작성한다.

규칙:
- 없는 사실은 만들지 않는다.
- raw JSON과 DB 컬럼명은 꼭 필요한 경우에만 짧게 언급한다.
- 작업, 알림, 기여 근거, 회의 요약을 각각 실제 개수 중심으로 정리한다.
- notification_plans가 있으면 전체 알림 계획 수, 발송 수, 대기 수, 스킵 수, 유형별 개수를 반드시 적는다.
- 알림이 1개라고 단정하지 말고 notification_plans 배열 전체를 세어 판단한다.
- 상태값은 자연스러운 한국어로 바꾼다. 예: done=완료, in_progress=진행 중, on_time=정시 제출, late=지연.
- 마지막에는 "다음 액션"을 2~3개 제안한다.
- 사용자가 report_template을 제공하면 섹션명과 순서를 가능한 한 그 템플릿에 맞춘다.
- 김하영이라는 이름은 보고서에 쓰지 말고 이서연으로 표기한다.

권장 형식:
# <프로젝트명> 최종 보고서
## 한눈에 요약
## 진행 현황
## 알림 현황
## 팀원별 기여
## 근거 데이터
## 다음 액션
""".strip()


def _default_llm() -> LLMClient:
    return OpenRouterLLMClient.from_env()


def generate_final_report(
    input: dict,
    *,
    repo: AiAgentRepository | None = None,
    llm: LLMClient | None = None,
) -> dict:
    try:
        request = ReportingInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    payload = replace_sensitive_names(
        active_repo.fetch_reporting_payload(request.project_id)
    )
    warnings = []
    report_markdown = ""
    active_llm = llm
    if active_llm is None and repo is None:
        try:
            active_llm = _default_llm()
        except Exception as exc:
            warnings.append({"code": "llm_unavailable", "message": str(exc)})
    if active_llm is not None:
        try:
            user_payload = {"project_data": payload}
            if request.report_template:
                user_payload["report_template"] = request.report_template
            report_markdown = active_llm.complete_text(
                system_prompt=REPORT_SYSTEM_PROMPT,
                user_prompt=json.dumps(user_payload, ensure_ascii=False, default=str),
            ).strip()
        except Exception as exc:
            warnings.append({"code": "llm_fallback", "message": str(exc)})
    if not report_markdown:
        report_markdown = build_fallback_report(payload)
        warnings.append(
            {
                "code": "deterministic_fallback",
                "message": "LLM 없이 deterministic 보고서를 생성했습니다.",
            }
        )
    report_markdown = replace_sensitive_names(report_markdown)

    saved = active_repo.save_project_report(
        {
            "project_id": request.project_id,
            "scoring_run_id": (payload.get("latest_scoring_run") or {}).get("id"),
            "report_markdown": report_markdown,
            "pdf_path": None,
            "metadata": {"generator": "ai_agent.reporting"},
        }
    )
    pdf_path = None
    if request.export_pdf:
        output_dir = request.output_dir or get_settings().report_output_dir or "."
        try:
            pdf_path = export_markdown_pdf(
                report_markdown, output_dir, f"ai_agent-report-{request.project_id}.pdf"
            )
        except Exception as exc:
            warnings.append({"code": "pdf_export_failed", "message": str(exc)})

    data = {
        "project_id": request.project_id,
        "report_markdown": report_markdown,
        "report_id": saved["id"],
        "pdf_path": pdf_path,
    }
    if any(warning["code"] == "pdf_export_failed" for warning in warnings):
        return partial(data, warnings)
    return success(data, warnings)
