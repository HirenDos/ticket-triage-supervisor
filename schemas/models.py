# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Pydantic models, enums, and LangGraph TriageState TypedDict for the
Support Ticket Triage Supervisor system.
"""

from __future__ import annotations

import operator
from enum import Enum
from typing import Annotated, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class Priority(str, Enum):
    """Case priority levels for triage output."""

    P1 = "P1"  # Regulatory risk / data loss / >100 tenants
    P2 = "P2"  # Workflow blocked / financial discrepancy
    P3 = "P3"  # Single user issue / cosmetic bug
    P4 = "P4"  # Enhancement / low-impact config


class Effort(str, Enum):
    """Engineering effort estimates."""

    XS = "XS"  # < 2 hours
    S = "S"    # 2–4 hours
    M = "M"    # 4–8 hours
    L = "L"    # 1–3 days
    XL = "XL"  # > 3 days


class Severity(str, Enum):
    """Finding severity levels."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Attachment(BaseModel):
    """A file attachment submitted with a support case."""

    filename: str
    content_type: str       # "image" | "log" | "csv" | "pdf" | "text"
    content: str            # base64 for images, raw text for logs/csv
    size_bytes: int


class SupportCase(BaseModel):
    """
    Incoming support case payload — the root input to the triage system.

    All fields are required unless explicitly optional (system_module).
    """

    model_config = ConfigDict(strict=True)

    case_id: str
    case_title: str
    case_description: str
    attachments: list[Attachment] = []
    reporter_role: str
    system_module: str | None
    created_at: str


class CasePayload(BaseModel):
    """
    Slimmed-down case sent to each worker agent.

    Contains only domain-relevant attachments to reduce token usage.
    """

    case_id: str
    case_title: str
    case_description: str
    relevant_attachments: list[Attachment]  # filtered to domain-relevant only
    domain: str
    routing_reason: str                     # why supervisor routed here


class TestCase(BaseModel):
    """A single test case for validating a fix."""

    title: str
    precondition: str
    steps: list[str]
    expected_result: str


class Recommendation(BaseModel):
    """A structured fix recommendation with ownership hint."""

    title: str
    steps: list[str]
    owner_hint: str         # "engineering" | "support" | "customer" | "config"
    priority: Severity


class ImpactAnalysis(BaseModel):
    """Analysis of who and what is affected by the reported issue."""

    affected_modules: list[str]
    estimated_tenants_affected: int | None
    regulatory_risk: bool
    regulatory_risk_description: str | None
    financial_impact: bool
    financial_impact_description: str | None


class EscalationFlag(BaseModel):
    """Flag indicating a case or finding requires human escalation."""

    reason: str
    suggested_escalation_path: str
    urgency: Severity


class DomainFinding(BaseModel):
    """
    Base class for all worker agent findings.

    Each domain agent returns a subclass of this with domain-specific fields.
    """

    domain: str
    severity: Severity
    root_cause: str
    fix_steps: list[str]
    impact: str
    test_cases: list[TestCase]
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence: list[str] = []


class ComplianceFinding(DomainFinding):
    """Finding from the Compliance specialist agent."""

    domain: str = "compliance"
    affected_regulation: str
    program_type: str       # HUD | LIHTC | HOME | RD | STATE


class VoucherFinding(DomainFinding):
    """Finding from the Voucher specialist agent."""

    domain: str = "voucher"
    voucher_type: str


class CertificationFinding(DomainFinding):
    """Finding from the Certification specialist agent."""

    domain: str = "certification"
    cert_type: str


class BillingFinding(DomainFinding):
    """Finding from the Billing specialist agent."""

    domain: str = "billing"
    discrepancy_amount: float | None


class DataFinding(DomainFinding):
    """Finding from the Data specialist agent."""

    domain: str = "data"
    data_operation: str
    records_affected: int | None


class ConfigFinding(DomainFinding):
    """Finding from the Config specialist agent."""

    domain: str = "config"
    config_area: str


class RoutingDecision(BaseModel):
    """
    The supervisor's routing decision after case classification.

    Records which domains were selected, why, and with what confidence.
    """

    domains_selected: list[str]
    routing_confidence: float
    matched_keywords: dict[str, list[str]]  # domain → matched keywords
    routing_reason: str
    fallback_used: bool


class TriageReport(BaseModel):
    """
    Final structured output from the triage supervisor.

    Written to both .md and .json in outputs/ for every run.
    """

    model_config = ConfigDict(strict=True)

    case_id: str
    priority: Priority
    effort_estimate: Effort
    domains_investigated: list[str]
    routing_decision: RoutingDecision
    root_cause_summary: str
    findings: list[DomainFinding]           # sorted HIGH → LOW
    fix_recommendations: list[Recommendation]
    impact_analysis: ImpactAnalysis
    test_guidance: list[TestCase]
    escalation_flags: list[EscalationFlag]
    confidence: float = Field(ge=0.0, le=1.0)
    processing_time_seconds: float
    agents_invoked: list[str]
    audit_log: list[str]


# ---------------------------------------------------------------------------
# LangGraph State
# ---------------------------------------------------------------------------

class TriageState(TypedDict):
    """
    LangGraph state for the full triage pipeline.

    findings and audit_log use Annotated[list, operator.add] so that
    worker agents accumulate results via fan-in without manual list.append().
    """

    # Input
    support_case: SupportCase

    # Routing (set by supervisor pre-routing)
    routing_decision: RoutingDecision | None
    case_payloads: dict[str, CasePayload]   # domain → payload

    # Accumulated findings (fan-in from all workers via Send())
    findings: Annotated[list[DomainFinding], operator.add]

    # Accumulated audit log
    audit_log: Annotated[list[str], operator.add]

    # Final output
    triage_report: TriageReport | None
    processing_start_time: float
