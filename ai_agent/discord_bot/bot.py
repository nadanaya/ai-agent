from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from ai_agent.common.privacy import replace_sensitive_names
from ai_agent.common.time import parse_datetime
from ai_agent.orchestration import format_orchestration_summary

from ai_agent import (
    dispatch_due_notifications,
    extract_contribution_evidence,
    generate_final_report,
    import_dev_events,
    orchestrate_project,
    score_project,
    summarize_meeting,
    track_schedule,
)

DISCORD_MESSAGE_LIMIT = 1900


def _discord_token() -> str | None:
    return os.environ.get("DISCORD_TOKEN") or os.environ.get("DISCORD_BOT_TOKEN")


def _chunk(text: str, size: int = DISCORD_MESSAGE_LIMIT) -> list[str]:
    if not text:
        return [""]
    return [text[index : index + size] for index in range(0, len(text), size)]


def _json_block(data: Any) -> str:
    return "```json\n" + json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n```"


def _markdown_block(text: str) -> str:
    return f"```markdown\n{text}\n```"


def _result_error_message(result: dict[str, Any]) -> str | None:
    if result.get("status") in {"success", "partial"}:
        return None
    errors = result.get("errors") or []
    if not errors:
        return "요청 처리에 실패했습니다."
    return "\n".join(
        f"- {error.get('code', 'error')}: {error.get('message', '')}"
        for error in errors
    )


def _exception_message(exc: Exception) -> str:
    message = str(exc) or exc.__class__.__name__
    if "SUPABASE_DB_URL is required" in message:
        return (
            "DB 연결 설정이 없습니다.\n"
            "`.env`에 `SUPABASE_DB_URL`을 추가한 뒤 봇을 다시 실행해 주세요.\n"
            "예: `SUPABASE_DB_URL=postgresql://postgres.<project-ref>:<password>@"
            "aws-0-<region>.pooler.supabase.com:5432/postgres`"
        )
    if "Supabase project REST URL" in message or "connection info string" in message:
        return (
            "`SUPABASE_DB_URL`에 Supabase REST URL이 들어가 있습니다.\n"
            "`https://...supabase.co`가 아니라 `postgresql://...`로 시작하는 "
            "Database connection string을 넣어 주세요."
        )
    if "OPENROUTER_API_KEY is required" in message:
        return "`OPENROUTER_API_KEY`가 없습니다. `.env`에 추가한 뒤 봇을 다시 실행해 주세요."
    return f"명령 처리 중 오류가 발생했습니다: `{message}`"


async def _send_chunks(
    send: Callable[..., Awaitable[Any]],
    text: str,
    *,
    markdown: bool = False,
) -> None:
    for part in _chunk(text):
        await send(_markdown_block(part) if markdown else part)


async def _send_json_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    await _send_chunks(send, _json_block(result))


async def _send_report_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return

    data = result.get("data") or {}
    report_markdown = data.get("report_markdown") or "보고서 내용이 비어 있습니다."
    await _send_chunks(send, report_markdown, markdown=True)

    pdf_path = data.get("pdf_path")
    if not pdf_path:
        return

    path = Path(pdf_path)
    if not path.exists():
        await send(f"PDF 경로가 반환됐지만 파일을 찾을 수 없습니다: `{pdf_path}`")
        return

    import discord

    await send(file=discord.File(str(path)))


async def _send_schedule_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    data = result.get("data") or {}
    updated_count = len(data.get("updated_tasks") or [])
    planned_count = len(data.get("notification_plan") or [])
    await send(
        "일정 평가 완료\n"
        f"- 상태 변경 작업: {updated_count}개\n"
        f"- 새 알림 계획: {planned_count}개\n"
        "실제 알림 발송은 `/dispatch_notifications` 또는 `!알림`으로 실행하세요."
    )


async def _send_dev_events_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    data = result.get("data") or {}
    sample_titles = [
        task.get("title", "제목 없음")
        for task in (data.get("saved_tasks") or [])[:5]
    ]
    title_lines = "\n".join(f"- {title}" for title in sample_titles)
    await send(
        "Dev-Event README 일정 동기화 완료\n"
        f"- 가져온 행사: {data.get('imported_event_count', 0)}개\n"
        f"- 저장/갱신한 일정: {data.get('saved_task_count', 0)}개\n"
        f"- 비활성화한 기존 일정: {data.get('cancelled_task_count', 0)}개\n"
        f"- 새 알림 계획: {data.get('notification_plan_count', 0)}개\n"
        f"{title_lines}\n"
        "실제 알림 발송은 `/dispatch_notifications` 또는 `!알림`으로 실행하세요."
    )


async def _send_dispatch_result(
    send: Callable[..., Awaitable[Any]],
    result: dict[str, Any],
    *,
    sent_messages: list[str],
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    data = result.get("data") or {}
    for message in sent_messages:
        await send(message)
    if not sent_messages:
        next_notifications = data.get("next_notifications") or []
        next_lines = []
        for item in next_notifications[:5]:
            planned_at = parse_datetime(str(item.get("planned_at"))).strftime(
                "%Y-%m-%d %H:%M KST"
            )
            next_lines.append(
                f"- {planned_at} / {item.get('notification_type')}: "
                f"{item.get('task_title', '제목 없음')}"
            )
        next_text = (
            "\n다음 예정 알림:\n" + "\n".join(next_lines)
            if next_lines
            else "\n다음 예정 알림도 없습니다."
        )
        await send(
            "발송할 알림이 없습니다.\n"
            f"- 새로 저장한 알림 계획: {data.get('created_plan_count', 0)}개\n"
            f"- 정리한 과거/중복 알림: {data.get('skipped_count', 0)}개"
            f"{next_text}"
        )
        return
    await send(
        f"알림 발송 완료: {data.get('dispatched_count', len(sent_messages))}개\n"
        f"새로 저장한 알림 계획: {data.get('created_plan_count', 0)}개\n"
        f"정리한 과거/중복 알림: {data.get('skipped_count', 0)}개"
    )


async def _send_evidence_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    data = result.get("data") or {}
    events = data.get("events") or []
    if not events:
        await send(
            "추출된 기여 evidence가 없습니다.\n"
            "회의 요약 또는 채팅 로그를 먼저 저장하거나, 직접 로그를 입력해 주세요."
        )
        return
    summary = "\n".join(
        f"- {event.get('actor')}: {event.get('contribution_type')} "
        f"({event.get('confidence')})"
        for event in events[:10]
    )
    await send(
        "기여 evidence 추출 완료\n"
        f"- 추출: {len(events)}개\n"
        f"- 저장: {data.get('saved_evidence_count', 0)}개\n"
        f"{summary}"
    )


async def _send_meeting_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return
    data = result.get("data") or {}
    meeting = data.get("meeting_data") or {}
    generated = "예" if data.get("generated_raw_chat") else "아니오"
    await send(
        "회의 요약 저장 완료\n"
        f"- 요약 ID: {data.get('saved_summary_id')}\n"
        f"- 저장된 작업: {data.get('saved_task_count', 0)}개\n"
        f"- 가상 채팅 로그 생성: {generated}\n"
        f"- 주제: {meeting.get('core_topic', '미정')}\n"
        f"- 요약: {meeting.get('summary', '')}"
    )


async def _send_score_result(
    send: Callable[..., Awaitable[Any]], result: dict[str, Any]
) -> None:
    error_message = _result_error_message(result)
    if error_message:
        await send(error_message)
        return

    data = result.get("data") or {}
    scoring_run = data.get("scoring_run") or {}
    scores = data.get("member_scores") or []
    if not scores:
        await send("기여도 계산 결과가 없습니다.")
        return

    def score_value(item: dict[str, Any]) -> float:
        try:
            return float(item.get("score") or 0)
        except (TypeError, ValueError):
            return 0.0

    top_scores = sorted(scores, key=score_value, reverse=True)[:10]
    lines = [
        "기여도 계산 완료",
        f"실행 ID: {scoring_run.get('id', '미정')}",
        f"대상 인원: {len(scores)}명",
    ]
    for item in top_scores:
        member = replace_sensitive_names(
            item.get("member_name") or f"member-{item.get('member_id')}"
        )
        lines.append(
            f"{member}: {score_value(item):.2f}점 "
            f"(완료 {float(item.get('completed_task_share') or 0):.2f}, "
            f"정시 {float(item.get('on_time_task_share') or 0):.2f}, "
            f"근거 {float(item.get('evidence_share') or 0):.2f})"
        )
    await send("\n".join(lines))


def _build_bot() -> Any:
    try:
        import discord
        from discord.ext import commands
    except ImportError as exc:
        raise RuntimeError(
            "discord.py is not installed. Run `uv sync` or `uv run ai_agent-discord` "
            "so project dependencies are installed."
        ) from exc

    intents = discord.Intents.default()
    intents.message_content = True
    bot = commands.Bot(command_prefix="!", intents=intents)

    @bot.event
    async def setup_hook() -> None:
        guild_id = os.environ.get("DISCORD_GUILD_ID")
        if guild_id:
            guild = discord.Object(id=int(guild_id))
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
        else:
            synced = await bot.tree.sync()
        print(f"Synced {len(synced)} Discord command(s)")

    @bot.event
    async def on_ready() -> None:
        user = bot.user.name if bot.user else "ai_agent"
        print(f"{user} Discord bot ready")

    @bot.event
    async def on_command_error(
        ctx: commands.Context, error: commands.CommandError
    ) -> None:
        if isinstance(error, commands.MissingRequiredArgument):
            usage = {
                "회의요약": "!회의요약 101 thread-1 2026-07-26 [회의 채팅 로그]",
                "?뚯쓽?붿빟": "!회의요약 101 thread-1 2026-07-26 [회의 채팅 로그]",
                "일정": "!일정 101",
                "?쇱젙": "!일정 101",
                "알림": "!알림 101",
                "?뚮┝": "!알림 101",
                "기여추출": "!기여추출 101 [채팅 로그]",
                "湲곗뿬異붿텧": "!기여추출 101 [채팅 로그]",
                "dev_events": "!dev_events 101",
                "complete_project": "!complete_project 101",
            }.get(ctx.command.name if ctx.command else "")
            if usage:
                await ctx.send(f"필수 값이 빠졌습니다.\n사용법: `{usage}`")
                return
        raise error

    @bot.tree.command(name="hello", description="Check whether the ai_agent bot is alive.")
    async def hello_slash(interaction: discord.Interaction) -> None:
        await interaction.response.send_message("AI Agent bot is ready.")

    @bot.tree.command(
        name="summarize_meeting",
        description="Summarize meeting chat and save extracted action items.",
    )
    async def summarize_meeting_slash(
        interaction: discord.Interaction,
        project_id: str,
        thread_id: str | None = None,
        base_date: str | None = None,
        raw_chat: str | None = None,
    ) -> None:
        await interaction.response.defer()
        try:
            payload = {"project_id": project_id}
            if thread_id:
                payload["thread_id"] = thread_id
            if base_date:
                payload["base_date"] = base_date
            if raw_chat:
                payload["raw_chat"] = raw_chat
            result = summarize_meeting(payload)
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_meeting_result(interaction.followup.send, result)

    @bot.tree.command(
        name="track_schedule",
        description="Update schedule status and create notification plans.",
    )
    async def track_schedule_slash(
        interaction: discord.Interaction, project_id: str
    ) -> None:
        await interaction.response.defer()
        try:
            result = track_schedule({"project_id": project_id})
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_schedule_result(interaction.followup.send, result)

    @bot.tree.command(
        name="import_dev_events",
        description="Import brave-people/Dev-Event README schedules and create alerts.",
    )
    async def import_dev_events_slash(
        interaction: discord.Interaction,
        project_id: str,
        limit: int = 50,
    ) -> None:
        await interaction.response.defer()
        try:
            result = import_dev_events(
                {
                    "project_id": project_id,
                    "limit": limit,
                    "notification_intensity": "strong",
                }
            )
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_dev_events_result(interaction.followup.send, result)

    @bot.tree.command(
        name="dispatch_notifications",
        description="Send due schedule notifications to this channel.",
    )
    async def dispatch_notifications_slash(
        interaction: discord.Interaction,
        project_id: str,
        limit: int = 20,
    ) -> None:
        await interaction.response.defer()
        sent_messages: list[str] = []

        def collect_send(plan: dict[str, Any], message: str) -> None:
            sent_messages.append(message)

        try:
            result = dispatch_due_notifications(
                {"project_id": project_id, "limit": limit},
                send=collect_send,
            )
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return

        await _send_dispatch_result(
            interaction.followup.send,
            result,
            sent_messages=sent_messages,
        )

    @bot.tree.command(
        name="extract_evidence",
        description="Extract contribution evidence from meeting or chat logs.",
    )
    async def extract_evidence_slash(
        interaction: discord.Interaction,
        project_id: str,
        raw_chat: str | None = None,
        save: bool = True,
    ) -> None:
        await interaction.response.defer()
        try:
            payload = {"project_id": project_id, "save": save}
            if raw_chat:
                payload["raw_chat"] = raw_chat
            result = extract_contribution_evidence(payload)
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_evidence_result(interaction.followup.send, result)

    @bot.tree.command(
        name="score_project",
        description="Calculate deterministic member contribution scores.",
    )
    async def score_project_slash(
        interaction: discord.Interaction, project_id: str
    ) -> None:
        await interaction.response.defer()
        try:
            result = score_project({"project_id": project_id})
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_score_result(interaction.followup.send, result)

    @bot.tree.command(
        name="generate_report",
        description="Generate the final Markdown report for a project.",
    )
    async def generate_report_slash(
        interaction: discord.Interaction,
        project_id: str,
        export_pdf: bool = False,
    ) -> None:
        await interaction.response.defer()
        try:
            result = generate_final_report(
                {"project_id": project_id, "export_pdf": export_pdf}
            )
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_report_result(interaction.followup.send, result)

    @bot.tree.command(
        name="complete_project",
        description="Score a project, then generate its final report.",
    )
    async def complete_project_slash(
        interaction: discord.Interaction,
        project_id: str,
        export_pdf: bool = True,
    ) -> None:
        await interaction.response.defer()
        try:
            scoring = score_project({"project_id": project_id})
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        error_message = _result_error_message(scoring)
        if error_message:
            await interaction.followup.send("기여도 계산 실패:\n" + error_message)
            return
        await _send_score_result(interaction.followup.send, scoring)
        await interaction.followup.send("최종 보고서를 생성합니다.")
        try:
            report = generate_final_report(
                {"project_id": project_id, "export_pdf": export_pdf}
            )
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return
        await _send_report_result(interaction.followup.send, report)

    @bot.tree.command(
        name="orchestrate_project",
        description="Run the manager agent across schedule, scoring, and reporting agents.",
    )
    async def orchestrate_project_slash(
        interaction: discord.Interaction,
        project_id: str,
        export_pdf: bool = False,
        report_template: str | None = None,
    ) -> None:
        await interaction.response.defer()
        try:
            result = orchestrate_project(
                {
                    "project_id": project_id,
                    "goal": "complete_project",
                    "export_pdf": export_pdf,
                    "report_template": report_template,
                }
            )
        except Exception as exc:
            await interaction.followup.send(_exception_message(exc))
            return

        data = result.get("data") or {}
        final_report = data.get("final_report_markdown")
        if final_report:
            await _send_chunks(
                interaction.followup.send,
                format_orchestration_summary(data),
                markdown=True,
            )
            await _send_chunks(interaction.followup.send, final_report, markdown=True)
            return
        await _send_json_result(interaction.followup.send, result)

    @bot.command(name="hello")
    async def hello_text(ctx: commands.Context) -> None:
        await ctx.send("AI Agent bot is ready.")

    @bot.command(name="report")
    async def report_text(
        ctx: commands.Context, project_id: str, export_pdf: bool = False
    ) -> None:
        async with ctx.typing():
            try:
                result = generate_final_report(
                    {"project_id": project_id, "export_pdf": export_pdf}
                )
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_report_result(ctx.send, result)

    @bot.command(name="회의요약", aliases=["?뚯쓽?붿빟"])
    async def summarize_meeting_text(
        ctx: commands.Context,
        project_id: str | None = None,
        thread_id: str | None = None,
        base_date: str | None = None,
        *,
        raw_chat: str | None = None,
    ) -> None:
        if not project_id:
            await ctx.send("사용법: `!회의요약 101` 또는 `!회의요약 101 thread-1 2026-07-26 [회의 채팅 로그]`")
            return
        async with ctx.typing():
            try:
                payload = {"project_id": project_id}
                if thread_id:
                    payload["thread_id"] = thread_id
                if base_date:
                    payload["base_date"] = base_date
                if raw_chat:
                    payload["raw_chat"] = raw_chat
                result = summarize_meeting(payload)
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_meeting_result(ctx.send, result)

    @bot.command(name="일정", aliases=["?쇱젙"])
    async def track_schedule_text(
        ctx: commands.Context, project_id: str | None = None
    ) -> None:
        if not project_id:
            await ctx.send("사용법: `!일정 101`")
            return
        async with ctx.typing():
            try:
                result = track_schedule({"project_id": project_id})
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_schedule_result(ctx.send, result)

    @bot.command(name="dev_events")
    async def import_dev_events_text(
        ctx: commands.Context, project_id: str | None = None, limit: int = 50
    ) -> None:
        if not project_id:
            await ctx.send("사용법: `!dev_events 101`")
            return
        async with ctx.typing():
            try:
                result = import_dev_events(
                    {
                        "project_id": project_id,
                        "limit": limit,
                        "notification_intensity": "strong",
                    }
                )
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_dev_events_result(ctx.send, result)

    @bot.command(name="알림", aliases=["?뚮┝"])
    async def dispatch_notifications_text(
        ctx: commands.Context, project_id: str | None = None, limit: int = 20
    ) -> None:
        if not project_id:
            await ctx.send("사용법: `!알림 101`")
            return
        sent_messages: list[str] = []

        def collect_send(plan: dict[str, Any], message: str) -> None:
            sent_messages.append(message)

        async with ctx.typing():
            try:
                result = dispatch_due_notifications(
                    {"project_id": project_id, "limit": limit},
                    send=collect_send,
                )
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_dispatch_result(ctx.send, result, sent_messages=sent_messages)

    @bot.command(name="기여추출", aliases=["湲곗뿬異붿텧"])
    async def extract_evidence_text(
        ctx: commands.Context, project_id: str | None = None, *, raw_chat: str | None = None
    ) -> None:
        if not project_id:
            await ctx.send("사용법: `!기여추출 101` 또는 `!기여추출 101 [채팅 로그]`")
            return
        async with ctx.typing():
            try:
                payload = {"project_id": project_id}
                if raw_chat:
                    payload["raw_chat"] = raw_chat
                result = extract_contribution_evidence(payload)
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await _send_evidence_result(ctx.send, result)

    @bot.command(name="complete_project")
    async def complete_project_text(
        ctx: commands.Context, project_id: str, export_pdf: bool = True
    ) -> None:
        async with ctx.typing():
            try:
                scoring = score_project({"project_id": project_id})
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
            error_message = _result_error_message(scoring)
            if error_message:
                await ctx.send("기여도 계산 실패:\n" + error_message)
                return
            try:
                report = generate_final_report(
                    {"project_id": project_id, "export_pdf": export_pdf}
                )
            except Exception as exc:
                await ctx.send(_exception_message(exc))
                return
        await ctx.send("기여도 계산 완료. 최종 보고서를 생성했습니다.")
        await _send_report_result(ctx.send, report)

    return bot


def main() -> None:
    load_dotenv(override=False)
    token = _discord_token()
    if not token:
        raise RuntimeError("DISCORD_TOKEN or DISCORD_BOT_TOKEN is required.")

    bot = _build_bot()
    bot.run(token)


if __name__ == "__main__":
    main()
