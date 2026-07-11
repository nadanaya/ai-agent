import json
import os
from typing import Any, Callable

import requests

from ai_agent._utils.env import load_env


SYSTEM_PROMPT = (
    "당신은 디스코드 기반 팀 활동 관리 에이전트의 프로젝트 종료 리포트 작성자입니다. "
    "회의 요약, 액션 아이템, 일정 모니터링, 기여도, 위험 로그를 종합해 "
    "검토 가능한 한국어 Markdown 종료 리포트를 작성하세요. "
    "제공된 데이터에 없는 사실은 추측하지 말고, 불확실한 항목은 확인 필요로 표시하세요."
)

load_env()


def _compact_payload(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "audit_id": data.get("audit_id"),
        "metadata": data.get("metadata", {}),
        "project_payload": data.get("payload", {}),
        "risk_analysis": data.get("risk_analysis", {}),
        "responsibility": data.get("responsibility", {}),
    }


def _report_prompt(data: dict[str, Any]) -> str:
    return (
        "아래 데이터를 바탕으로 프로젝트 종료 리포트를 작성하세요.\n\n"
        f"{json.dumps(_compact_payload(data), ensure_ascii=False, indent=2)}\n\n"
        "리포트 역할:\n"
        "- 회의 요약/액션 아이템 추출 에이전트와 일정 모니터링 에이전트의 결과를 최종 종료 관점에서 종합합니다.\n"
        "- 프로젝트가 어떤 상태로 종료되는지, 무엇이 완료되었는지, 남은 리스크와 후속 조치는 무엇인지 명확히 정리합니다.\n"
        "- 팀원별 기여도와 책임 검토는 점수와 근거를 함께 제시합니다.\n\n"
        "필수 섹션:\n"
        "1. 프로젝트 종료 요약\n"
        "2. 주요 성과 및 완료 범위\n"
        "3. 회의/액션 아이템 반영 결과\n"
        "4. 일정 및 리스크 검토\n"
        "5. 팀원별 기여도와 책임 검토\n"
        "6. 최종 판정 및 후속 조치\n\n"
        "작성 규칙:\n"
        "- 전체 문서는 한국어 Markdown으로 작성합니다.\n"
        "- 팀원별 기여도는 반드시 Markdown 표로 작성합니다.\n"
        "- project_payload.members에 있는 모든 팀원을 표에 포함합니다. 저성과자만 필터링해서 출력하지 않습니다.\n"
        "- 저성과자는 전체 팀원 표의 검토 메모에 표시하고, 필요하면 표 아래에 별도 요약으로 한 번 더 언급합니다.\n"
        "- 감정적 표현은 피하고, 데이터 근거 중심으로 간결하게 작성합니다.\n"
        "- 데이터가 부족한 항목은 임의 생성하지 말고 '확인 필요' 또는 '기록 없음'으로 표시합니다."
    )


def _generate_with_openrouter(data: dict[str, Any]) -> str:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")

    model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _report_prompt(data)},
            ],
            "temperature": 0.25,
        },
        timeout=600,
    )
    response.raise_for_status()

    body = response.json()
    choices = body.get("choices", [])
    if not choices:
        raise RuntimeError(f"OpenRouter returned no choices: {body}")

    content = choices[0].get("message", {}).get("content", "").strip()
    if not content:
        raise RuntimeError(f"OpenRouter returned an empty response: {body}")

    return content


def _format_value(value: Any, default: str = "기록 없음") -> str:
    if value is None or value == "":
        return default
    return str(value)


def _task_owner(task: dict[str, Any]) -> str:
    return _format_value(task.get("member_id") or task.get("assigned_to"), "담당자 확인 필요")


def _member_name(member: dict[str, Any]) -> str:
    return _format_value(member.get("name") or member.get("member_id"), "이름 없음")


def _score_value(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_score(value: Any) -> str:
    score = _score_value(value)
    if score is None:
        return "기여도 데이터 없음"
    return f"{score:.1f}"


def _member_contribution_status(member: dict[str, Any], low_performers: set[str]) -> str:
    name = _member_name(member)
    score = _score_value(member.get("contribution_score"))
    if score is None:
        return "기여도 데이터 없음"
    if name in low_performers or score < 60:
        return "기여 기준 미달 확인 필요"
    return "정상 범위"


def _member_table_lines(members: list[dict[str, Any]], responsibility: dict[str, Any]) -> list[str]:
    low_performers = set(responsibility.get("low_performers", []))
    lines = [
        "| 팀원 | 역할 | 기여도 점수 | 검토 메모 |",
        "| --- | --- | ---: | --- |",
    ]
    for member in members:
        name = _member_name(member)
        lines.append(
            f"| {name} | {_format_value(member.get('role'), '역할 기록 없음')} | "
            f"{_format_score(member.get('contribution_score'))} | "
            f"{_member_contribution_status(member, low_performers)} |"
        )
    return lines


def _ensure_all_members_in_report(content: str, data: dict[str, Any]) -> str:
    members = data.get("payload", {}).get("members", [])
    if not members:
        return content

    has_member_table = "| 팀원" in content or "| 이름" in content or "| 멤버" in content
    missing_members = [
        _member_name(member)
        for member in members
        if _member_name(member) not in content
    ]
    if has_member_table and not missing_members:
        return content

    table = "\n".join(_member_table_lines(members, data.get("responsibility", {})))
    return (
        f"{content.rstrip()}\n\n"
        "## 팀원별 기여도 전체 목록\n"
        f"{table}\n"
    )


def _generate_fallback_report(data: dict[str, Any]) -> str:
    payload = data.get("payload", {})
    risk_analysis = data.get("risk_analysis", {})
    responsibility = data.get("responsibility", {})

    project = payload.get("project_info", {})
    members = payload.get("members", [])
    tasks = payload.get("tasks", [])
    contribution_events = payload.get("contribution_events", [])
    risks = payload.get("risk_logs", [])

    total_tasks = project.get("total_tasks", len(tasks))
    completed_tasks = project.get("completed_tasks", 0)
    late_tasks = project.get("late_tasks", 0)
    final_score = payload.get("final_score", 0)

    lines = [
        "# 프로젝트 종료 리포트",
        "",
        "## 1. 프로젝트 종료 요약",
        f"- 프로젝트명: {_format_value(project.get('name'))}",
        f"- 수행 기간: {_format_value(project.get('start_date'), '시작일 기록 없음')} ~ {_format_value(project.get('end_date'), '종료일 기록 없음')}",
        f"- 최종 점수: {final_score}",
        f"- 작업 완료 현황: 총 {total_tasks}개 중 {completed_tasks}개 완료",
        f"- 지연 작업 수: {late_tasks}개",
        "",
        "## 2. 주요 성과 및 완료 범위",
    ]

    if tasks:
        completed = [task for task in tasks if str(task.get("status", "")).lower() in {"completed", "complete", "done"}]
        if completed:
            for task in completed[:10]:
                lines.append(
                    f"- 완료: {_format_value(task.get('title'), '제목 없음')} "
                    f"(담당: {_task_owner(task)})"
                )
            if len(completed) > 10:
                lines.append(f"- 그 외 완료 작업 {len(completed) - 10}개")
        else:
            lines.append("- 완료 작업 목록이 별도로 기록되지 않았습니다.")
    else:
        lines.append("- 작업 상세 목록이 없어 완료 범위는 집계 수치로만 확인됩니다.")

    lines.extend(["", "## 3. 회의/액션 아이템 반영 결과"])
    if contribution_events:
        for event in contribution_events:
            lines.append(
                f"- {_format_value(event.get('summary') or event.get('name'), '활동 요약 없음')} "
                f"(유형: {_format_value(event.get('activity_type') or event.get('role'))}, "
                f"근거 점수: {event.get('contribution_score', event.get('confidence', 0))})"
            )
    else:
        lines.append("- 회의 요약 또는 액션 아이템 기반 기여 이벤트가 기록되지 않았습니다.")

    lines.extend(["", "## 4. 일정 및 리스크 검토"])
    if risks:
        lines.extend(f"- {risk}" for risk in risks)
    elif risk_analysis.get("summary"):
        lines.append(f"- {risk_analysis['summary']}")
    else:
        lines.append("- 종료 시점에 별도 리스크 로그가 없습니다.")

    lines.extend(["", "## 5. 팀원별 기여도와 책임 검토"])
    if members:
        lines.extend(_member_table_lines(members, responsibility))
        low_performers = set(responsibility.get("low_performers", []))
        if low_performers:
            lines.append("")
            lines.append(f"- 저성과자 확인 대상: {', '.join(sorted(low_performers))}")
    else:
        lines.append("- 팀원별 기여도 데이터가 없습니다.")

    lines.extend(["", "## 6. 최종 판정 및 후속 조치"])
    if late_tasks or risks or responsibility.get("low_performers"):
        lines.append("- 프로젝트는 종료 처리되었으나, 지연/리스크/책임 검토 항목에 대한 후속 확인이 필요합니다.")
    else:
        lines.append("- 프로젝트는 주요 종료 기준을 충족한 상태로 기록됩니다.")
    lines.append("- 모든 수치는 저장소와 데이터베이스에 기록된 입력 데이터를 기준으로 산출되었습니다.")

    return "\n".join(lines)


def generate_report(data: dict[str, Any]) -> dict[str, str]:
    report_generator: Callable[[dict[str, Any]], str] | None = data.get("report_generator")
    if report_generator is not None:
        content = report_generator(data)
    elif os.getenv("OPENROUTER_API_KEY"):
        try:
            content = _generate_with_openrouter(data)
        except requests.RequestException:
            content = _generate_fallback_report(data)
    else:
        content = _generate_fallback_report(data)

    content = _ensure_all_members_in_report(content, data)
    return {"report": content}
