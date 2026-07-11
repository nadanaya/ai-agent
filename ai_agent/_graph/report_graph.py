from typing import Any, Callable, TypedDict

from langgraph import graph
from langgraph.graph import END, START, StateGraph

from ai_agent._graph.nodes.report import generate_report
from ai_agent._graph.nodes.responsibility import responsibility_node
from ai_agent._graph.nodes.risk import risk_node
from ai_agent._graph.nodes.score import score_node


class GraphState(TypedDict, total=False):
    audit_id: str
    payload: dict[str, Any]
    metadata: dict[str, Any]
    risk_analysis: dict[str, Any]
    responsibility: dict[str, Any]
    report: str
    report_generator: Callable[[dict[str, Any]], str]


def build_audit_graph():
    graph = StateGraph(GraphState)

    graph.add_node("score", score_node)
    graph.add_node("risk", risk_node)
    graph.add_node("responsibility", responsibility_node)
    graph.add_node("report", generate_report)

    graph.add_edge(START, "score")
    graph.add_edge("score", "risk")
    graph.add_edge("risk", "responsibility")
    graph.add_edge("responsibility", "report")
    graph.add_edge("report", END)

    return graph.compile()
