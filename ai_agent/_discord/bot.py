import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

import discord
from discord.ext import commands

from ai_agent._graph.report_graph import build_audit_graph
from ai_agent._services.db import fetch_history, init_db, save_audit
from ai_agent._services.pdf import generate_pdf
from ai_agent._utils.env import load_env


load_env()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DISCORD_GUILD_ID = os.getenv("DISCORD_GUILD_ID")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = PROJECT_ROOT / "audit_archive"
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _default_metadata(payload: dict[str, Any], audit_id: str, file_hash: str) -> dict[str, Any]:
    project = payload.get("project_info", {}).get("name", "Unknown")
    return {
        "audit_id": audit_id,
        "project": project,
        "score": payload.get("final_score", 0),
        "hash": file_hash,
    }


def _parse_payload(file_bytes: bytes) -> dict[str, Any]:
    return json.loads(file_bytes.decode("utf-8"))


def _archive_filename(project_name: str, audit_id: str) -> Path:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = SAFE_FILENAME_RE.sub("_", project_name.strip().lower()).strip("._") or "audit"
    return ARCHIVE_DIR / f"{safe_name}_{audit_id}.pdf"


audit_graph = build_audit_graph()


def run_audit_pipeline(
    file_bytes: bytes,
    audit_id: int | str,
    report_generator: Callable[[dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    init_db()
    payload = _parse_payload(file_bytes)
    file_hash = hashlib.sha256(file_bytes).hexdigest()[:12]
    metadata = _default_metadata(payload, str(audit_id), file_hash)

    state: dict[str, Any] = {
        "audit_id": str(audit_id),
        "payload": payload,
        "metadata": metadata,
    }
    if report_generator is not None:
        state["report_generator"] = report_generator

    result = audit_graph.invoke(state)
    result["metadata"]["score"] = result["payload"].get("final_score", 0)

    output_path = _archive_filename(result["metadata"]["project"], str(audit_id))
    generate_pdf(result["report"], result["metadata"], str(output_path))
    result["filename"] = str(output_path)

    save_audit(
        project_name=result["metadata"]["project"],
        score=result["metadata"]["score"],
        hash_value=result["metadata"]["hash"],
        file_path=str(output_path),
        member_count=len(result["payload"].get("members", [])),
        total_tasks=result["payload"].get("project_info", {}).get("total_tasks"),
        completed_tasks=result["payload"].get("project_info", {}).get("completed_tasks"),
    )
    return result


def _chunk(text: str, size: int = 1900) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


def _complete_project(project_id: int, audit_id: int | str) -> tuple[str, dict[str, Any]]:
    from ai_agent._services.project_data import complete_project

    completion = complete_project(project_id, str(audit_id), run_audit_pipeline)
    status_update = completion["status_update"]
    result = completion["audit_result"]

    previous_status = status_update.get("previous_status")
    if previous_status == "completed":
        message = "Project was already marked as completed. A fresh final audit report was generated anyway."
    else:
        message = (
            f"Project status updated from `{previous_status or 'unknown'}` "
            "to `completed` and the final audit report is ready."
        )

    return message, result


async def _send_report(send: Callable[..., Any], result: dict[str, Any]) -> None:
    for part in _chunk(result["report"]):
        await send(f"```markdown\n{part}\n```")

    await send(file=discord.File(result["filename"]))


def _strip_bot_mention(text: str) -> str:
    content = text.strip()
    if bot.user is None:
        return content

    mentions = (f"<@{bot.user.id}>", f"<@!{bot.user.id}>")
    for mention in mentions:
        if content.startswith(mention):
            return content[len(mention) :].strip()

    return content


def _find_complete_project_id(content: str) -> int | None:
    for raw_line in content.splitlines():
        line = _strip_bot_mention(raw_line)
        parts = line.split()
        if len(parts) >= 2 and parts[0] in {"/complete_project", "!complete_project"}:
            return int(parts[1])

    return None


def _has_hello(content: str) -> bool:
    return any(_strip_bot_mention(line) in {"/hello", "hello"} for line in content.splitlines())


intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree


@bot.event
async def setup_hook() -> None:
    if DISCORD_GUILD_ID:
        guild = discord.Object(id=int(DISCORD_GUILD_ID))
        tree.copy_global_to(guild=guild)
        synced = await tree.sync(guild=guild)
    else:
        synced = await tree.sync()

    print(f"Synced {len(synced)} Discord command(s)")


@tree.command(name="audit", description="Generate a project audit report from database data.")
async def audit(interaction: discord.Interaction, project_id: int) -> None:
    await interaction.response.defer()
    try:
        from ai_agent._services.project_data import fetch_project_data

        payload = fetch_project_data(project_id)
        file_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        result = run_audit_pipeline(file_bytes, str(interaction.id))
    except Exception as exc:
        await interaction.followup.send(f"Audit generation failed: {exc}")
        return

    await _send_report(interaction.followup.send, result)


@tree.command(
    name="complete_project",
    description="Mark a project as completed and generate the final audit PDF.",
)
async def complete_project_cmd(interaction: discord.Interaction, project_id: int) -> None:
    await interaction.response.defer()
    try:
        message, result = _complete_project(project_id, str(interaction.id))
    except Exception as exc:
        await interaction.followup.send(f"Project completion failed: {exc}")
        return

    await interaction.followup.send(message)
    await _send_report(interaction.followup.send, result)


@bot.command(name="complete_project")
async def complete_project_text(ctx: commands.Context, project_id: int) -> None:
    async with ctx.typing():
        try:
            message, result = _complete_project(project_id, str(ctx.message.id))
        except Exception as exc:
            await ctx.send(f"Project completion failed: {exc}")
            return

    await ctx.send(message)
    await _send_report(ctx.send, result)


@bot.command(name="hello")
async def hello(ctx: commands.Context) -> None:
    await ctx.send("Hello!")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    content = message.content
    try:
        project_id = _find_complete_project_id(content)
    except ValueError:
        await message.channel.send("Project id must be a number. Example: `/complete_project 101`")
        return

    if project_id is not None:
        await message.channel.send(f"Generating final audit PDF for project `{project_id}`...")
        async with message.channel.typing():
            try:
                response, result = _complete_project(project_id, str(message.id))
            except Exception as exc:
                await message.channel.send(f"Project completion failed: {exc}")
                return

        await message.channel.send(response)
        await _send_report(message.channel.send, result)
        return

    if _has_hello(content):
        await message.channel.send("Hello!")
        return

    await bot.process_commands(message)


@tree.command(name="audit_history", description="Show recent audit runs.")
async def audit_history(interaction: discord.Interaction, limit: int = 5) -> None:
    rows = fetch_history(limit=limit)
    if not rows:
        await interaction.response.send_message("No audit history found.")
        return

    message = "Recent audit history\n\n"
    for project_name, score, created_at in rows:
        message += f"{project_name} | {score} | {created_at[:10]}\n"

    await interaction.response.send_message(message)


@bot.event
async def on_ready() -> None:
    print("ai-agent audit bot ready")


def main() -> None:
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN is not set.")

    init_db()
    bot.run(DISCORD_TOKEN)


if __name__ == "__main__":
    main()
