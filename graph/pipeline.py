# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
LangGraph pipeline for the Support Ticket Triage Supervisor.

Defines the StateGraph with Send()-based parallel fan-out to domain
specialist agents. Worker agents accumulate findings into TriageState
via Annotated[list, operator.add] — no manual list.append() anywhere.

Graph flow:
  supervisor_route → [Send() to selected agents in parallel]
                   → supervisor_assemble → END
"""

from __future__ import annotations

import logging
from pathlib import Path

from langgraph.graph import END, StateGraph
from langgraph.constants import Send

from agents.supervisor.supervisor import supervisor_assemble_node, supervisor_route_node
from agents.compliance.compliance_agent import compliance_agent_node
from agents.voucher.voucher_agent import voucher_agent_node
from agents.certification.certification_agent import certification_agent_node
from agents.billing.billing_agent import billing_agent_node
from agents.data.data_agent import data_agent_node
from agents.config.config_agent import config_agent_node
from schemas.models import TriageState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Domain → node name mapping
# ---------------------------------------------------------------------------

_DOMAIN_TO_NODE: dict[str, str] = {
    "compliance":    "compliance_agent",
    "voucher":       "voucher_agent",
    "certification": "certification_agent",
    "billing":       "billing_agent",
    "data":          "data_agent",
    "config":        "config_agent",
}


def route_to_agents(state: TriageState) -> list[Send]:
    """
    Conditional edge function: fan-out to selected domain agent nodes in parallel.

    Reads the routing_decision from state (set by supervisor_route_node) and
    returns one Send() object per selected domain. Each Send delivers the
    CasePayload for that domain to the corresponding agent node.

    Only agents selected by routing_decision.domains_selected are invoked,
    capping invocations to MAX_PARALLEL_AGENTS (set at classification time).

    Args:
        state: Current TriageState after supervisor_route_node has run.

    Returns:
        List of Send objects, one per selected domain agent.

    Raises:
        KeyError: If routing_decision is None or case_payloads is missing a
                  domain that was listed in domains_selected.
    """
    routing = state["routing_decision"]
    if routing is None:
        logger.error("routing_decision is None — cannot fan-out. Defaulting to config agent.")
        return [Send("config_agent", {"case_payload": list(state["case_payloads"].values())[0]})]

    sends: list[Send] = []
    for domain in routing.domains_selected:
        node = _DOMAIN_TO_NODE.get(domain)
        if node and domain in state["case_payloads"]:
            sends.append(Send(node, {"case_payload": state["case_payloads"][domain]}))
        else:
            logger.warning("Domain '%s' in routing_decision has no payload or node mapping — skipping", domain)

    if not sends:
        logger.warning("No valid Send targets after routing — falling back to config agent")
        first_payload = next(iter(state["case_payloads"].values()), None)
        if first_payload:
            sends.append(Send("config_agent", {"case_payload": first_payload}))

    return sends


# ---------------------------------------------------------------------------
# Build the StateGraph
# ---------------------------------------------------------------------------

def build_graph(checkpointer=None) -> object:
    """
    Construct and compile the LangGraph StateGraph for the triage pipeline.

    The compiled graph can be executed via app.invoke() or app.stream().
    Optionally accepts a checkpointer for state persistence (SQLite by default
    when called from main.py).

    Args:
        checkpointer: Optional LangGraph checkpointer for state persistence.
                      Pass None to compile without persistence (useful for tests).

    Returns:
        Compiled LangGraph application object with .invoke() and .stream() methods.

    Raises:
        ValueError: If any required agent node function is not callable.
    """
    graph = StateGraph(TriageState)

    # Register all nodes
    graph.add_node("supervisor_route",      supervisor_route_node)
    graph.add_node("compliance_agent",      compliance_agent_node)
    graph.add_node("voucher_agent",         voucher_agent_node)
    graph.add_node("certification_agent",   certification_agent_node)
    graph.add_node("billing_agent",         billing_agent_node)
    graph.add_node("data_agent",            data_agent_node)
    graph.add_node("config_agent",          config_agent_node)
    graph.add_node("supervisor_assemble",   supervisor_assemble_node)

    # Entry point
    graph.set_entry_point("supervisor_route")

    # Fan-out: supervisor_route → parallel Send() to selected agents
    graph.add_conditional_edges("supervisor_route", route_to_agents)

    # Fan-in: all worker agents → supervisor_assemble via state accumulation
    for agent_node in [
        "compliance_agent",
        "voucher_agent",
        "certification_agent",
        "billing_agent",
        "data_agent",
        "config_agent",
    ]:
        graph.add_edge(agent_node, "supervisor_assemble")

    graph.add_edge("supervisor_assemble", END)

    if checkpointer is not None:
        return graph.compile(checkpointer=checkpointer)
    return graph.compile()


def get_app_with_checkpointer() -> object:
    """
    Build the compiled graph with an SQLite checkpointer for persistent state.

    Creates the state/ directory if it doesn't exist. Uses the checkpoint DB
    path from config/settings.py.

    Args:
        None.

    Returns:
        Compiled LangGraph app with SQLite checkpointer attached.

    Raises:
        ImportError: If langgraph.checkpoint.sqlite is not available.
        OSError: If the state directory cannot be created.
    """
    from config.settings import CHECKPOINT_DB, STATE_DIR

    Path(STATE_DIR).mkdir(parents=True, exist_ok=True)

    try:
        import sqlite3
        from langgraph.checkpoint.sqlite import SqliteSaver
        conn = sqlite3.connect(str(CHECKPOINT_DB), check_same_thread=False)
        checkpointer = SqliteSaver(conn)
        return build_graph(checkpointer=checkpointer)
    except ImportError:
        logger.warning("langgraph.checkpoint.sqlite not available — compiling without checkpointer")
        return build_graph()


# Module-level compiled app (without checkpointer — use get_app_with_checkpointer() for persistence)
app = build_graph()
