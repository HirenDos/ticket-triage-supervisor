# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Supervisor agent: two-phase orchestrator for the ticket triage pipeline.

Phase 1 — supervisor_route_node: classifies the incoming case and builds
    CasePayload objects for each selected domain agent.

Phase 2 — supervisor_assemble_node: collects all DomainFinding objects,
    synthesizes a TriageReport via Claude, and writes .md + .json output.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from config.settings import (
    ALL_DOMAINS,
    ATTACHMENT_DOMAIN_HINTS,
    CLAUDE_MAX_TOKENS,
    CLAUDE_MODEL,
    ESCALATION_CONFIDENCE_THRESHOLD,
    FINDING_CONFIDENCE_FLOOR,
    OUTPUTS_DIR,
    SUPERVISOR_MAX_TOKENS,
)
from schemas.models import (
    Attachment,
    CasePayload,
    ComplianceFinding,
    ConfigFinding,
    BillingFinding,
    CertificationFinding,
    DataFinding,
    DomainFinding,
    EscalationFlag,
    Effort,
    ImpactAnalysis,
    Priority,
    Recommendation,
    Severity,
    TestCase,
    TriageReport,
    TriageState,
    VoucherFinding,
)
from skills.case_classifier import classify_case
from skills.parsing import check_truncation, extract_json

load_dotenv()
logger = logging.getLogger(__name__)

_INSTRUCTIONS_PATH = Path(__file__).parent / "INSTRUCTIONS.md"

_DOMAIN_FINDING_CLASSES: dict[str, type[DomainFinding]] = {
    "compliance": ComplianceFinding,
    "voucher": VoucherFinding,
    "certification": CertificationFinding,
    "billing": BillingFinding,
    "data": DataFinding,
    "config": ConfigFinding,
}


def _load_instructions() -> str:
    """
    Load the supervisor INSTRUCTIONS.md from disk at runtime.

    Args:
        None.

    Returns:
        The full text of INSTRUCTIONS.md as a string.

    Raises:
        FileNotFoundError: If INSTRUCTIONS.md is not found at the expected path.
    """
    if not _INSTRUCTIONS_PATH.exists():
        raise FileNotFoundError(f"Supervisor INSTRUCTIONS.md not found at {_INSTRUCTIONS_PATH}")
    return _INSTRUCTIONS_PATH.read_text(encoding="utf-8")


def _filter_attachments_for_domain(attachments: list[Attachment], domain: str) -> list[Attachment]:
    """
    Filter a list of attachments to those relevant to a specific domain.

    Uses ATTACHMENT_DOMAIN_HINTS from config/settings.py. An attachment is
    considered relevant if its filename contains any hint for the domain.

    Args:
        attachments: Full list of case attachments.
        domain: Domain name to filter for (e.g. "compliance").

    Returns:
        Filtered list of Attachment objects. Returns all attachments if no
        domain hints match any attachment filename.

    Raises:
        None.
    """
    hints = ATTACHMENT_DOMAIN_HINTS.get(domain, [])
    if not hints:
        return attachments

    relevant = [
        att for att in attachments
        if any(hint in att.filename.lower() for hint in hints)
    ]
    # If filtering removes everything, return all attachments (fail safe)
    return relevant if relevant else attachments


def supervisor_route_node(state: TriageState) -> dict:
    """
    Phase 1 supervisor node: classify the case and build per-domain payloads.

    Loads INSTRUCTIONS.md from disk, runs the case_classifier skill to get
    a RoutingDecision, then builds a CasePayload for each selected domain
    (with domain-filtered attachments). Stores results in state.

    Args:
        state: Current TriageState containing the incoming SupportCase.

    Returns:
        Dict with routing_decision, case_payloads, and audit_log update.

    Raises:
        FileNotFoundError: If INSTRUCTIONS.md is missing.
    """
    instructions = _load_instructions()  # noqa: F841 — available for system prompt use
    case = state["support_case"]

    logger.info("Supervisor routing case %s", case.case_id)

    routing = classify_case(case)

    case_payloads: dict[str, CasePayload] = {}
    for domain in routing.domains_selected:
        filtered = _filter_attachments_for_domain(case.attachments, domain)
        kw_str = ", ".join(routing.matched_keywords.get(domain, []))
        reason = (
            f"Selected for domain '{domain}' based on keywords: [{kw_str}]. "
            f"Overall routing confidence: {routing.routing_confidence:.2f}."
        )
        case_payloads[domain] = CasePayload(
            case_id=case.case_id,
            case_title=case.case_title,
            case_description=case.case_description,
            relevant_attachments=filtered,
            domain=domain,
            routing_reason=reason,
        )

    audit_entry = (
        f"[{datetime.now(timezone.utc).isoformat()}] Supervisor routing: "
        f"domains={routing.domains_selected}, "
        f"confidence={routing.routing_confidence:.2f}, "
        f"keywords={dict(routing.matched_keywords)}, "
        f"fallback={routing.fallback_used}"
    )

    return {
        "routing_decision": routing,
        "case_payloads": case_payloads,
        "audit_log": [audit_entry],
    }


def supervisor_assemble_node(state: TriageState) -> dict:
    """
    Phase 2 supervisor node: synthesize all domain findings into a TriageReport.

    Loads INSTRUCTIONS.md from disk, collects accumulated DomainFinding objects
    from state, discards low-confidence findings, sorts by severity, calls Claude
    to synthesize the report, then writes both .md and .json outputs.

    Args:
        state: Current TriageState with all worker findings accumulated.

    Returns:
        Dict with triage_report and final audit_log entry.

    Raises:
        FileNotFoundError: If INSTRUCTIONS.md is missing.
        anthropic.APIError: If the Claude synthesis call fails.
    """
    instructions = _load_instructions()
    case = state["support_case"]
    all_findings: list[DomainFinding] = state.get("findings", [])
    start_time = state.get("processing_start_time", time.time())

    # Discard low-confidence findings
    discarded: list[str] = []
    accepted: list[DomainFinding] = []
    for f in all_findings:
        if f.confidence < FINDING_CONFIDENCE_FLOOR:
            discarded.append(f"{f.domain} finding discarded (confidence {f.confidence:.2f} < {FINDING_CONFIDENCE_FLOOR})")
            logger.info("Discarding %s finding — confidence %.2f below floor", f.domain, f.confidence)
        else:
            accepted.append(f)

    # Sort: HIGH → MEDIUM → LOW
    sev_order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    accepted.sort(key=lambda f: sev_order.get(f.severity, 9))

    # Escalation check: flag if all findings have low confidence
    escalation_flags: list[EscalationFlag] = []
    if accepted and all(f.confidence < ESCALATION_CONFIDENCE_THRESHOLD for f in accepted):
        escalation_flags.append(EscalationFlag(
            reason="Low confidence across all domain agents — senior review required",
            suggested_escalation_path="Assign to senior support engineer for manual investigation",
            urgency=Severity.HIGH,
        ))

    findings_json = json.dumps(
        [f.model_dump() for f in accepted],
        indent=2,
        default=str,
    )

    # NOTE: instructions is set as system prompt — do NOT repeat it in the user message.
    prompt = f"""ORIGINAL CASE:
Case ID: {case.case_id}
Title: {case.case_title}
Description: {case.case_description}
Reporter Role: {case.reporter_role}
System Module: {case.system_module or "not specified"}

DOMAIN FINDINGS ({len(accepted)} accepted, {len(discarded)} discarded):
{findings_json}

Produce a triage report JSON object with EXACTLY these top-level keys:
{{
  "priority": "P1" | "P2" | "P3" | "P4",
  "effort_estimate": "XS" | "S" | "M" | "L" | "XL",
  "root_cause_summary": "2-3 sentence plain English summary",
  "fix_recommendations": [
    {{
      "title": "string",
      "steps": ["step1", "step2"],
      "owner_hint": "engineering" | "support" | "customer" | "config",
      "priority": "HIGH" | "MEDIUM" | "LOW"
    }}
  ],
  "impact_analysis": {{
    "affected_modules": ["module1"],
    "estimated_tenants_affected": null or integer,
    "regulatory_risk": true or false,
    "regulatory_risk_description": null or "string",
    "financial_impact": true or false,
    "financial_impact_description": null or "string"
  }},
  "test_guidance": [
    {{
      "title": "string",
      "precondition": "string",
      "steps": ["step1", "step2"],
      "expected_result": "string"
    }}
  ],
  "escalation_flags": [],
  "confidence": 0.85
}}

Rules:
- priority: P1=regulatory risk/data loss/>100 tenants, P2=blocked workflow/financial, P3=single user/cosmetic, P4=enhancement
- effort_estimate: XS=<2h, S=2-4h, M=4-8h, L=1-3d, XL=>3d
- fix_recommendations[].priority MUST be "HIGH", "MEDIUM", or "LOW" (not P1/P2/P3/P4)
- test_guidance: minimum 3 test cases
- Respond ONLY with the JSON object. No markdown fences. No explanation text."""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=SUPERVISOR_MAX_TOKENS,
        system=instructions,
        messages=[{"role": "user", "content": prompt}],
    )

    # Check for truncation before attempting to parse
    if response.stop_reason == "max_tokens":
        logger.error(
            "supervisor_assemble response was truncated (stop_reason=max_tokens). "
            "Increase SUPERVISOR_MAX_TOKENS in config/settings.py."
        )
        raise RuntimeError(
            "Claude response truncated during supervisor assembly. "
            "Increase SUPERVISOR_MAX_TOKENS in config/settings.py."
        )

    check_truncation(response, "supervisor_assemble")
    data = extract_json(response.content[0].text)

    processing_time = time.time() - start_time

    # Normalise priority — Claude sometimes returns "P1" vs "P2" etc.
    raw_priority = data.get("priority", "P2")
    try:
        priority_val = Priority(raw_priority)
    except ValueError:
        logger.warning("Unexpected priority value '%s' — defaulting to P2", raw_priority)
        priority_val = Priority.P2

    raw_effort = data.get("effort_estimate", "M")
    try:
        effort_val = Effort(raw_effort)
    except ValueError:
        logger.warning("Unexpected effort value '%s' — defaulting to M", raw_effort)
        effort_val = Effort.M

    # Build escalation flags — merge supervisor-generated ones with Claude's
    claude_flags = []
    for ef_data in data.get("escalation_flags", []):
        try:
            # Normalise urgency field
            if "urgency" in ef_data:
                ef_data["urgency"] = ef_data["urgency"].upper()
            claude_flags.append(EscalationFlag(**ef_data))
        except Exception:  # noqa: BLE001
            pass
    all_escalation_flags = escalation_flags + claude_flags

    # Build Recommendation objects — normalise priority (must be Severity, not Priority)
    _sev_remap = {"P1": "HIGH", "P2": "HIGH", "P3": "MEDIUM", "P4": "LOW"}
    recommendations: list[Recommendation] = []
    for r in data.get("fix_recommendations", []):
        raw_rec_priority = str(r.get("priority", "MEDIUM")).upper()
        r["priority"] = _sev_remap.get(raw_rec_priority, raw_rec_priority)
        try:
            recommendations.append(Recommendation(**r))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping malformed recommendation: %s — %s", r, exc)

    # Build the TriageReport
    domains_investigated = list({f.domain for f in accepted})
    if not domains_investigated:
        domains_investigated = state.get("routing_decision").domains_selected if state.get("routing_decision") else ALL_DOMAINS

    # Build test guidance with error tolerance
    test_guidance: list[TestCase] = []
    for tc in data.get("test_guidance", []):
        try:
            test_guidance.append(TestCase(**tc))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping malformed test case: %s — %s", tc, exc)

    # Build impact analysis with fallback defaults
    impact_data = data.get("impact_analysis", {})
    impact_analysis = ImpactAnalysis(
        affected_modules=impact_data.get("affected_modules", ["Unknown"]),
        estimated_tenants_affected=impact_data.get("estimated_tenants_affected"),
        regulatory_risk=bool(impact_data.get("regulatory_risk", False)),
        regulatory_risk_description=impact_data.get("regulatory_risk_description"),
        financial_impact=bool(impact_data.get("financial_impact", False)),
        financial_impact_description=impact_data.get("financial_impact_description"),
    )

    report = TriageReport(
        case_id=case.case_id,
        priority=priority_val,
        effort_estimate=effort_val,
        domains_investigated=domains_investigated,
        routing_decision=state["routing_decision"],
        root_cause_summary=data.get("root_cause_summary", "See domain findings for details."),
        findings=accepted,
        fix_recommendations=recommendations,
        impact_analysis=impact_analysis,
        test_guidance=test_guidance,
        escalation_flags=all_escalation_flags,
        confidence=float(data.get("confidence", 0.75)),
        processing_time_seconds=round(processing_time, 2),
        agents_invoked=domains_investigated,
        audit_log=list(state.get("audit_log", [])) + discarded,
    )

    # Write outputs
    _write_outputs(case, report)

    final_audit = (
        f"[{datetime.now(timezone.utc).isoformat()}] Triage complete. "
        f"Priority: {report.priority.value}, "
        f"Effort: {report.effort_estimate.value}, "
        f"Agents: {len(domains_investigated)}, "
        f"Findings: {len(accepted)}, "
        f"Escalation flags: {len(all_escalation_flags)}"
    )

    return {
        "triage_report": report,
        "audit_log": [final_audit],
    }


def _write_outputs(case, report: TriageReport) -> None:
    """
    Write the triage report to both .json and .md files in the outputs/ directory.

    Args:
        case: The original SupportCase (for title/description in .md).
        report: The completed TriageReport to serialize.

    Returns:
        None.

    Raises:
        OSError: If the outputs directory cannot be created or files cannot be written.
    """
    out_dir = Path(OUTPUTS_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / f"{report.case_id}_triage.json"
    md_path = out_dir / f"{report.case_id}_triage.md"

    # JSON output
    json_path.write_text(
        report.model_dump_json(indent=2),
        encoding="utf-8",
    )

    # Markdown output
    md_content = _render_markdown_report(case, report)
    md_path.write_text(md_content, encoding="utf-8")

    logger.info("Triage report written: %s and %s", json_path, md_path)


def _render_markdown_report(case, report: TriageReport) -> str:
    """
    Render a TriageReport as a structured Markdown document.

    Args:
        case: The original SupportCase (provides title, description, reporter info).
        report: The completed TriageReport to render.

    Returns:
        Full markdown string ready to write to a .md file.

    Raises:
        None.
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    agents_str = ", ".join(report.agents_invoked)

    lines: list[str] = [
        f"# Triage Report — {report.case_id}",
        f"**Generated:** {now}",
        f"**Priority:** {report.priority.value} | **Effort:** {report.effort_estimate.value}",
        f"**Agents Invoked:** {agents_str}",
        f"**Processing Time:** {report.processing_time_seconds}s",
        "",
        "---",
        "",
        "## Case Summary",
        f"**Title:** {case.case_title}",
        f"**Reporter:** {case.reporter_role} | **Module:** {case.system_module or 'N/A'}",
        f"**Description:** {case.case_description}",
        "",
        "---",
        "",
        "## Root Cause Analysis",
        report.root_cause_summary,
        "",
        "---",
        "",
        "## Domain Findings",
        "",
    ]

    high_findings = [f for f in report.findings if f.severity == Severity.HIGH]
    med_findings = [f for f in report.findings if f.severity == Severity.MEDIUM]
    low_findings = [f for f in report.findings if f.severity == Severity.LOW]

    def render_finding(f: DomainFinding) -> list[str]:
        parts = [
            f"#### Domain: {f.domain.upper()}",
            f"**Root Cause:** {f.root_cause}",
            f"**Impact:** {f.impact}",
            f"**Confidence:** {f.confidence:.0%}",
            "",
            "**Fix Steps:**",
        ]
        for i, step in enumerate(f.fix_steps, 1):
            parts.append(f"{i}. {step}")
        return parts

    lines.append("### 🔴 HIGH Severity Findings")
    if high_findings:
        for f in high_findings:
            lines.extend(render_finding(f))
            lines.append("")
    else:
        lines.append("_None_")
    lines.append("")

    lines.append("### 🟡 MEDIUM Severity Findings")
    if med_findings:
        for f in med_findings:
            lines.extend(render_finding(f))
            lines.append("")
    else:
        lines.append("_None_")
    lines.append("")

    lines.append("### 🟢 LOW Severity Findings")
    if low_findings:
        for f in low_findings:
            lines.extend(render_finding(f))
            lines.append("")
    else:
        lines.append("_None_")
    lines.append("")

    lines += [
        "---",
        "",
        "## Fix Recommendations",
        "",
    ]
    for i, rec in enumerate(report.fix_recommendations, 1):
        lines.append(f"**{i}. {rec.title}** _(Owner: {rec.owner_hint} | Priority: {rec.priority.value})_")
        for step in rec.steps:
            lines.append(f"   - {step}")
        lines.append("")

    impact = report.impact_analysis
    reg_risk = f"Yes — {impact.regulatory_risk_description}" if impact.regulatory_risk else "No"
    fin_impact = f"Yes — {impact.financial_impact_description}" if impact.financial_impact else "No"
    tenants = str(impact.estimated_tenants_affected) if impact.estimated_tenants_affected is not None else "Unknown"

    lines += [
        "---",
        "",
        "## Impact Analysis",
        "",
        "| Area | Detail |",
        "|---|---|",
        f"| Affected Modules | {', '.join(impact.affected_modules)} |",
        f"| Tenants Affected | {tenants} |",
        f"| Regulatory Risk | {reg_risk} |",
        f"| Financial Impact | {fin_impact} |",
        "",
        "---",
        "",
        "## Test Guidance",
        "",
        "| Title | Precondition | Steps | Expected Result |",
        "|---|---|---|---|",
    ]
    for tc in report.test_guidance:
        steps_str = "; ".join(tc.steps)
        lines.append(f"| {tc.title} | {tc.precondition} | {steps_str} | {tc.expected_result} |")

    lines.append("")
    lines.append("---")
    lines.append("")

    if report.escalation_flags:
        lines.append("## ⚠️ Escalation Flags")
        lines.append("")
        lines.append("> **Human review required for this case.**")
        lines.append("")
        for ef in report.escalation_flags:
            lines.append(f"- **{ef.urgency.value}**: {ef.reason}")
            lines.append(f"  - Suggested path: {ef.suggested_escalation_path}")
        lines.append("")
        lines.append("---")
        lines.append("")

    lines += [
        "*Generated by Ticket Triage Supervisor — Copyright (c) 2026 Hiren Doshi*",
        "*For production use, always verify findings against source systems*",
    ]

    return "\n".join(lines)
