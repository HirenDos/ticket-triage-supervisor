# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Billing specialist agent node for the ticket triage pipeline.

Analyzes billing and payment discrepancies: incorrect charges, missing
payments, subscription issues, refund processing, and financial
reconciliation errors in affordable housing software.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from config.settings import CLAUDE_MAX_TOKENS, CLAUDE_MODEL
from skills.parsing import check_truncation, extract_json
from schemas.models import (
    BillingFinding,
    Severity,
    TestCase,
)
from skills.attachment_reader import AttachmentContent, format_attachments_for_prompt

load_dotenv()
logger = logging.getLogger(__name__)

_INSTRUCTIONS_PATH = Path(__file__).parent / "INSTRUCTIONS.md"


def _load_instructions() -> str:
    """
    Load agents/billing/INSTRUCTIONS.md from disk at runtime.

    Args:
        None.

    Returns:
        Full text of INSTRUCTIONS.md.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not _INSTRUCTIONS_PATH.exists():
        raise FileNotFoundError(f"Billing INSTRUCTIONS.md not found at {_INSTRUCTIONS_PATH}")
    return _INSTRUCTIONS_PATH.read_text(encoding="utf-8")


def billing_agent_node(state: dict) -> dict:
    """
    LangGraph node for the Billing specialist agent.

    Receives a CasePayload via Send() state, calls Claude with the
    billing INSTRUCTIONS.md as the system prompt, parses the response
    into a BillingFinding, and returns it for accumulation into
    TriageState["findings"] via the Annotated[list, operator.add] reducer.

    Args:
        state: Dict containing "case_payload" (CasePayload) delivered via Send().

    Returns:
        Dict with "findings" (list containing one BillingFinding) and
        "audit_log" (list containing one audit string).

    Raises:
        FileNotFoundError: If INSTRUCTIONS.md is missing.
        anthropic.APIError: If the Claude API call fails.
    """
    instructions = _load_instructions()
    payload = state["case_payload"]

    attachment_texts: list[AttachmentContent] = []
    for att in payload.relevant_attachments:
        attachment_texts.append(
            AttachmentContent(
                filename=att.filename,
                content_type=att.content_type,
                text_content=att.content if att.content_type != "image" else None,
                image_base64=att.content if att.content_type == "image" else None,
                truncated=False,
                extraction_method="passthrough",
            )
        )
    attachments_str = format_attachments_for_prompt(attachment_texts)

    user_message = f"""CASE ID: {payload.case_id}
TITLE: {payload.case_title}
DESCRIPTION: {payload.case_description}
ATTACHMENTS:
{attachments_str}
ROUTING REASON: {payload.routing_reason}

Analyze this case from a billing specialist perspective.
Respond ONLY with valid JSON matching the BillingFinding schema:
{{
  "domain": "billing",
  "severity": "HIGH" | "MEDIUM" | "LOW",
  "discrepancy_amount": null | number,
  "root_cause": "string",
  "fix_steps": ["step1", "step2", ...],
  "impact": "string",
  "test_cases": [
    {{
      "title": "string",
      "precondition": "string",
      "steps": ["step1", "step2"],
      "expected_result": "string"
    }}
  ],
  "confidence": 0.0-1.0,
  "supporting_evidence": ["evidence1"]
}}"""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=CLAUDE_MAX_TOKENS,
        system=instructions,
        messages=[{"role": "user", "content": user_message}],
    )

    check_truncation(response, "billing_agent")
    data = extract_json(response.content[0].text)
    finding = BillingFinding(
        domain="billing",
        severity=Severity(data["severity"]),
        discrepancy_amount=data.get("discrepancy_amount"),
        root_cause=data["root_cause"],
        fix_steps=data.get("fix_steps", []),
        impact=data.get("impact", ""),
        test_cases=[TestCase(**tc) for tc in data.get("test_cases", [])],
        confidence=float(data.get("confidence", 0.75)),
        supporting_evidence=data.get("supporting_evidence", []),
    )

    audit_entry = (
        f"[{datetime.now(timezone.utc).isoformat()}] billing agent complete. "
        f"Severity: {finding.severity.value}, Confidence: {finding.confidence:.2f}"
    )

    logger.info("Billing agent: severity=%s confidence=%.2f", finding.severity.value, finding.confidence)

    return {
        "findings": [finding],
        "audit_log": [audit_entry],
    }
