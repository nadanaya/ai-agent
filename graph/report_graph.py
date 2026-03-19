import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph


class AuditGraphState(TypedDict, total=False):
    file_bytes: bytes
    audit_id: str
    payload: dict[str, Any]
    report: str
    hash: str
    filename: str
    metadata: dict[str, Any]


def build_audit_graph(
    *,
    compute_score: Callable[[dict[str, Any]], dict[str, Any]],
    generate_report: Callable[[dict[str, Any]], str],
    archive_path: Callable[[], Path],
):
    def parse_payload(state: AuditGraphState) -> AuditGraphState:
        payload = json.loads(state["file_bytes"].decode("utf-8"))
        return {"payload": payload}

    def score_payload(state: AuditGraphState) -> AuditGraphState:
        payload = copy.deepcopy(state["payload"])
        return {"payload": compute_score(payload)}

    def create_report(state: AuditGraphState) -> AuditGraphState:
        report = generate_report(state["payload"])
        return {"report": report}

    def prepare_artifacts(state: AuditGraphState) -> AuditGraphState:
        report_hash = hashlib.sha256(state["report"].encode("utf-8")).hexdigest()
        output_dir = archive_path()
        filename = str(output_dir / f"audit_{state['audit_id']}.pdf")
        metadata = {
            "project": state["payload"].get("project_info", {}).get("name", "Unknown"),
            "score": state["payload"].get("final_score", 0),
            "hash": report_hash,
        }
        return {
            "hash": report_hash,
            "filename": filename,
            "metadata": metadata,
        }

    builder = StateGraph(AuditGraphState)
    builder.add_node("parse_payload", parse_payload)
    builder.add_node("score_payload", score_payload)
    builder.add_node("create_report", create_report)
    builder.add_node("prepare_artifacts", prepare_artifacts)

    builder.add_edge(START, "parse_payload")
    builder.add_edge("parse_payload", "score_payload")
    builder.add_edge("score_payload", "create_report")
    builder.add_edge("create_report", "prepare_artifacts")
    builder.add_edge("prepare_artifacts", END)

    return builder.compile()
