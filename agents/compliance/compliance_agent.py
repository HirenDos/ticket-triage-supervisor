# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Compliance specialist agent node for the ticket triage pipeline.

Analyzes affordable housing compliance issues: income limits, AMI thresholds,
rent calculations, asset imputed income, student rules, and over-income
provisions under HUD, LIHTC, HOME, and RD programs.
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
    ComplianceFinding,
    Severity,
    TestCase,
    TriageState,
)
from skills.attachment_reader import AttachmentContent, format_attachments_for_prompt

load_dotenv()
logger = logging.getLogger(__name__)

_INSTRUCTIONS_PATH = Path(__file__).parent / "INSTRUCTIONS.md"


def _load_instructions() -> str:
    """
    Load agents/compliance/INSTRUCTIONS.md from disk at runtime.

    Args:
        None.

    Returns:
        Full text of INSTRUCTIONS.md.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not _INSTRUCTIONS_PATH.exists():
        raise FileNotFoundError(f"Compliance INSTRUCTIONS.md not found at {_INSTRUCTIONS_PATH}")
    return _INSTRUCTIONS_PATH.read_text(encoding="utf-8")


def compliance_agent_node(state: dict) -> dict:
    """
    LangGraph node for the Compliance specialist agent.

    Receives a CasePayload via Send() state, calls Claude with the
    compliance INSTRUCTIONS.md as the system prompt, parses the response
    into a ComplianceFinding, and returns it for accumulation into
    TriageState["findings"] via the Annotated[list, operator.add] reducer.

    Args:
        state: Dict containing "case_payload" (CasePayload) delivered via Send().

    Returns:
        Dict with "findings" (list containing one ComplianceFinding) and
        "audit_log" (list containing one audit string).

    Raises:
        FileNotFoundError: If INSTRUCTIONS.md is missing.
        anthropic.APIError: If the Claude API call fails.
    """
    instructions = _load_instructions()
    payload = state["case_payload"]

    # Format attachments for prompt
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

Analyze this case from a compliance specialist perspective.
Respond ONLY with valid JSON matching the ComplianceFinding schema:
{{
  "domain": "compliance",
  "severity": "HIGH" | "MEDIUM" | "LOW",
  "root_cause": "string",
  "affected_regulation": "string (e.g. LIHTC IRC Section 42(g)(2))",
  "program_type": "HUD" | "LIHTC" | "HOME" | "RD" | "STATE",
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
  "supporting_evidence": ["evidence1", "evidence2"]
}}"""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=CLAUDE_MAX_TOKENS,
        system=instructions,
        messages=[{"role": "user", "content": user_message}],
    )

    check_truncation(response, "compliance_agent")
    data = extract_json(response.content[0].text)
    finding = ComplianceFinding(
        domain="compliance",
        severity=Severity(data["severity"]),
        root_cause=data["root_cause"],
        affected_regulation=data.get("affected_regulation", "Not specified"),
        program_type=data.get("program_type", "HUD"),
        fix_steps=data.get("fix_steps", []),
        impact=data.get("impact", ""),
        test_cases=[TestCase(**tc) for tc in data.get("test_cases", [])],
        confidence=float(data.get("confidence", 0.75)),
        supporting_evidence=data.get("supporting_evidence", []),
    )

    audit_entry = (
        f"[{datetime.now(timezone.utc).isoformat()}] compliance agent complete. "
        f"Severity: {finding.severity.value}, Confidence: {finding.confidence:.2f}"
    )

    logger.info("Compliance agent: severity=%s confidence=%.2f", finding.severity.value, finding.confidence)

    return {
        "findings": [finding],
        "audit_log": [audit_entry],
    }
