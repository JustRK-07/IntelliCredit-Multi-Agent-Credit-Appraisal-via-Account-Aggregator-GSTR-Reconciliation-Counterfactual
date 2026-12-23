"""The LangGraph pipeline, and the counterfactual search that re-runs it."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterator
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import agents
from .schema import AgentReport, Application, Evidence

RANK = {"reject": 0, "conditional": 1, "approve": 2}


class State(TypedDict):
    application: Application
    reports: Annotated[dict[str, AgentReport], lambda a, b: a | b]


def _node(name: str, run: Callable) -> Callable[[State], dict]:
    def node(state: State) -> dict:
        started = time.perf_counter()
        report = run(state["application"], state["reports"])
        report.details["ms"] = round((time.perf_counter() - started) * 1000, 2)
        return {"reports": {name: report}}
    return node


def build_graph():
    """documents -> (financials, gst, bank, diligence in parallel) -> risk -> decision"""
    graph = StateGraph(State)
    parallel = {"financials": agents.financial_agent, "gst": agents.gst_agent,
                "bank": agents.bank_agent, "diligence": agents.diligence_agent}
    graph.add_node("documents", _node("documents", agents.document_agent))
    graph.add_edge(START, "documents")
    for name, run in parallel.items():
        graph.add_node(name, _node(name, run))
        graph.add_edge("documents", name)
    graph.add_node("risk", _node("risk", agents.risk_agent))
    graph.add_edge(list(parallel), "risk")
    graph.add_node("decision", _node("decision", agents.decision_agent))
    graph.add_edge("risk", "decision")
    graph.add_edge("decision", END)
    return graph.compile()


GRAPH = build_graph()


def stream(app: Application) -> Iterator[AgentReport]:
    """Yield each agent's report as it finishes."""
    for update in GRAPH.stream({"application": app, "reports": {}}, stream_mode="updates"):
        for change in update.values():
            yield from change["reports"].values()


def run(app: Application) -> dict[str, AgentReport]:
    return GRAPH.invoke({"application": app, "reports": {}})["reports"]


def outcome(reports: dict[str, AgentReport]) -> str:
    return reports["decision"].details["outcome"]


# ------------------------------------------------------------------ counterfactuals
# Levers move whole lakhs and whole months, so the suggestion shown is exactly the one that was checked.


def _smaller_loan(app: Application, x: float) -> Application:
    return app.model_copy(update={"loan": app.loan.model_copy(update={"amount": max(1, math.floor(app.loan.amount * (1 - x)))})})


def _longer_tenor(app: Application, x: float) -> Application:
    months = round(app.loan.tenor_months + x * (120 - app.loan.tenor_months))
    return app.model_copy(update={"loan": app.loan.model_copy(update={"tenor_months": months})})


def _more_collateral(app: Application, x: float) -> Application:
    return app.model_copy(update={"loan": app.loan.model_copy(update={"collateral_value": math.ceil(app.loan.collateral_value + x * 2 * app.loan.amount)})})


def _more_equity(app: Application, x: float) -> Application:
    """Promoters pay in capital that is used to repay existing debt."""
    last = app.accounts[-1]
    paid = min(last.total_debt, math.ceil(x * last.total_debt))
    new = last.model_copy(update={"total_debt": last.total_debt - paid, "net_worth": last.net_worth + paid})
    return app.model_copy(update={"accounts": [*app.accounts[:-1], new]})


LEVERS: dict[str, tuple[Callable[[Application, float], Application], float, Callable[[Application, Application], str]]] = {
    "smaller_loan": (_smaller_loan, 0.75, lambda a, b: f"Reduce the loan from ₹{a.loan.amount:,.0f} lakh to ₹{b.loan.amount:,.0f} lakh."),
    "longer_tenor": (_longer_tenor, 1.0, lambda a, b: f"Extend the tenor from {a.loan.tenor_months} to {b.loan.tenor_months} months."),
    "more_collateral": (_more_collateral, 1.0, lambda a, b: f"Raise collateral from ₹{a.loan.collateral_value:,.0f} lakh to ₹{b.loan.collateral_value:,.0f} lakh."),
    "more_equity": (_more_equity, 1.0, lambda a, b: f"Put in ₹{b.accounts[-1].net_worth - a.accounts[-1].net_worth:,.0f} lakh of promoter equity to repay debt."),
}


def counterfactuals(app: Application, reports: dict[str, AgentReport] | None = None) -> list[dict[str, Any]]:
    """The smallest single change per lever that improves the recommendation by one step.

    Every suggestion is checked by running the whole pipeline on the changed application.
    """
    now = RANK[outcome(reports or run(app))]
    if now == RANK["approve"]:
        return []
    found = []
    for name, (change, limit, describe) in LEVERS.items():
        if name == "longer_tenor" and app.loan.tenor_months >= 120:
            continue

        def better(x: float, change=change) -> bool:
            return RANK[outcome(run(change(app, x)))] > now

        if not better(limit):
            continue
        low, high = 0.0, limit
        for _ in range(12):
            mid = (low + high) / 2
            low, high = (low, mid) if better(mid) else (mid, high)
        changed = change(app, high)
        after = run(changed)
        found.append({"lever": name, "change": describe(app, changed), "outcome": outcome(after),
                      "score": agents.value(after, "risk", "score"), "size": round(high, 4)})
    return sorted(found, key=lambda c: c["size"])


# ------------------------------------------------------------------ provenance


def resolve(app: Application, path: str) -> list[Any]:
    """Look up an evidence path such as `accounts[2].ebitda` or `gst[*].itc_2a`."""
    nodes: list[Any] = [app]
    for part in path.replace("]", "").replace("[", ".").split("."):
        if part == "*":
            nodes = [item for node in nodes for item in node]
        elif part.isdigit():
            nodes = [node[int(part)] for node in nodes]
        else:
            nodes = [getattr(node, part) for node in nodes]
    return nodes


def all_evidence(reports: dict[str, AgentReport]) -> list[Evidence]:
    return [e for r in reports.values() for e in r.evidence]
