"""ai-agent package."""

from ai_agent._utils.runtime import configure_runtime

configure_runtime()

from ai_agent._discord.bot import run_audit_pipeline

__all__ = ["run_audit_pipeline"]
