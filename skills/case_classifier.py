# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Case classifier skill: two-stage domain classification for support cases.

Stage 1 — keyword matching (no API call, fast).
Stage 2 — Claude semantic classification (API call, used when Stage 1 is
           ambiguous or yields no results).
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime

import anthropic
from dotenv import load_dotenv

from skills.parsing import check_truncation, extract_json
from config.settings import (
    ALL_DOMAINS,
    CLAUDE_MAX_TOKENS,
    CLAUDE_MODEL,
    DOMAIN_KEYWORDS,
    KEYWORD_CONFIDENCE_THRESHOLD,
    MAX_PARALLEL_AGENTS,
)
from schemas.models import RoutingDecision, SupportCase

load_dotenv()
logger = logging.getLogger(__name__)


def classify_case(case: SupportCase, max_domains: int = MAX_PARALLEL_AGENTS) -> RoutingDecision:
    """
    Classify a support case into one or more domain categories.

    Uses a two-stage approach:
      Stage 1 — keyword matching against DOMAIN_KEYWORDS in config/settings.py.
                Returns immediately if one or more domains match with
                sufficient confidence (>= KEYWORD_CONFIDENCE_THRESHOLD).
      Stage 2 — Claude semantic classification. Invoked only when Stage 1
                yields zero matches or total confidence is below threshold.

    Falls back to routing to ALL domains if the Claude call fails or the case
    description is empty.

    Args:
        case: The incoming SupportCase to classify.
        max_domains: Maximum number of domains to select (default 3).

    Returns:
        RoutingDecision with selected domains, confidence, matched keywords,
        routing reason, and fallback flag.

    Raises:
        None — all errors are caught and trigger the all-domains fallback.
    """
    combined_text = _build_search_text(case)

    if not combined_text.strip():
        logger.warning("Case %s has empty description — routing to all domains", case.case_id)
        return _all_domains_fallback(case.case_id, reason="Empty case description")

    stage1_result = _keyword_stage(combined_text)

    # Stage 1 sufficient: at least one domain matched with high confidence
    if stage1_result["matched_domains"] and stage1_result["max_confidence"] >= KEYWORD_CONFIDENCE_THRESHOLD:
        selected = _select_top_domains(stage1_result["domain_scores"], max_domains)
        return RoutingDecision(
            domains_selected=selected,
            routing_confidence=stage1_result["max_confidence"],
            matched_keywords=stage1_result["matched_keywords"],
            routing_reason=_build_routing_reason(selected, stage1_result["matched_keywords"]),
            fallback_used=False,
        )

    # Stage 2: keyword stage was insufficient — ask Claude
    logger.info("Case %s: Stage 1 confidence low (%.2f) — invoking Stage 2 Claude classification",
                case.case_id, stage1_result["max_confidence"])
    try:
        return _claude_stage(case, stage1_result, max_domains)
    except Exception as exc:  # noqa: BLE001
        logger.error("Stage 2 Claude classification failed for %s: %s — routing to all domains", case.case_id, exc)
        return _all_domains_fallback(case.case_id, reason=f"Claude classification error: {exc}")


def _build_search_text(case: SupportCase) -> str:
    """
    Combine case title, description, and system_module into a single searchable string.

    Args:
        case: The SupportCase to extract text from.

    Returns:
        Lowercase combined text string.

    Raises:
        None.
    """
    parts = [case.case_title, case.case_description]
    if case.system_module:
        parts.append(case.system_module)
    return " ".join(parts).lower()


def _keyword_stage(text: str) -> dict:
    """
    Run keyword matching against all domain keyword lists.

    Calculates a confidence score per domain based on the fraction of keywords
    from that domain that appear in the combined case text.

    Args:
        text: Lowercased combined case text.

    Returns:
        Dict with keys: matched_domains, domain_scores, matched_keywords, max_confidence.

    Raises:
        None.
    """
    domain_scores: dict[str, float] = {}
    matched_keywords: dict[str, list[str]] = {}

    for domain, keywords in DOMAIN_KEYWORDS.items():
        hits = [kw for kw in keywords if kw.lower() in text]
        if hits:
            # Confidence grows with number of unique keyword hits, saturating at 5+ matches
            score = min(1.0, 0.50 + len(set(hits)) * 0.10)
            domain_scores[domain] = score
            matched_keywords[domain] = list(set(hits))

    matched_domains = list(domain_scores.keys())
    max_confidence = max(domain_scores.values(), default=0.0)

    return {
        "matched_domains": matched_domains,
        "domain_scores": domain_scores,
        "matched_keywords": matched_keywords,
        "max_confidence": max_confidence,
    }


def _select_top_domains(domain_scores: dict[str, float], max_domains: int) -> list[str]:
    """
    Select the top N domains by score, capped at max_domains.

    Args:
        domain_scores: Dict mapping domain name → confidence score.
        max_domains: Maximum number of domains to return.

    Returns:
        List of domain names sorted by score descending.

    Raises:
        None.
    """
    sorted_domains = sorted(domain_scores.items(), key=lambda x: x[1], reverse=True)
    return [d for d, _ in sorted_domains[:max_domains]]


def _build_routing_reason(domains: list[str], matched_keywords: dict[str, list[str]]) -> str:
    """
    Build a human-readable routing reason string for the audit log.

    Args:
        domains: List of selected domain names.
        matched_keywords: Dict mapping domain → list of matched keyword strings.

    Returns:
        Formatted routing reason string.

    Raises:
        None.
    """
    parts = []
    for d in domains:
        kws = matched_keywords.get(d, [])
        if kws:
            parts.append(f"{d} (keywords: {', '.join(kws[:3])})")
        else:
            parts.append(d)
    return "Keyword match: " + "; ".join(parts)


def _claude_stage(case: SupportCase, stage1_result: dict, max_domains: int) -> RoutingDecision:
    """
    Use Claude to semantically classify a case when keyword matching is insufficient.

    Sends the full case to Claude with a structured prompt requesting a JSON
    response containing domain selections and reasoning.

    Args:
        case: The SupportCase to classify.
        stage1_result: Partial results from Stage 1 keyword matching (may have weak hits).
        max_domains: Maximum number of domains Claude should select.

    Returns:
        RoutingDecision populated from Claude's response.

    Raises:
        anthropic.APIError: If the Claude API call fails.
        json.JSONDecodeError: If Claude's response cannot be parsed.
        KeyError: If the response JSON is missing required fields.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    client = anthropic.Anthropic(api_key=api_key)

    domain_list = ", ".join(ALL_DOMAINS)
    prompt = f"""You are a support case domain classifier for affordable housing software.

Available domains: {domain_list}

Classify the following support case into 1–{max_domains} relevant domains.

CASE ID: {case.case_id}
TITLE: {case.case_title}
DESCRIPTION: {case.case_description}
SYSTEM MODULE: {case.system_module or "not specified"}
REPORTER ROLE: {case.reporter_role}

Respond ONLY with valid JSON in this exact format:
{{
  "domains_selected": ["domain1", "domain2"],
  "routing_confidence": 0.85,
  "matched_keywords": {{"domain1": ["keyword1", "keyword2"], "domain2": ["keyword3"]}},
  "routing_reason": "Brief explanation of why these domains were selected",
  "fallback_used": false
}}

Rules:
- Select 1 to {max_domains} domains maximum
- routing_confidence: float 0.0–1.0 reflecting your certainty
- Only include domains from the available list
- If the case is genuinely ambiguous, set fallback_used: true and include all relevant domains"""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=CLAUDE_MAX_TOKENS,
        messages=[{"role": "user", "content": prompt}],
    )

    check_truncation(response, "case_classifier")
    data = extract_json(response.content[0].text)

    # Merge Stage 1 keyword hints if Stage 2 didn't find them
    merged_keywords = {**stage1_result.get("matched_keywords", {}), **data.get("matched_keywords", {})}

    return RoutingDecision(
        domains_selected=data["domains_selected"][:max_domains],
        routing_confidence=float(data["routing_confidence"]),
        matched_keywords=merged_keywords,
        routing_reason=data["routing_reason"],
        fallback_used=bool(data.get("fallback_used", False)),
    )


def _all_domains_fallback(case_id: str, reason: str) -> RoutingDecision:
    """
    Return a RoutingDecision that routes to all 6 domains.

    Used as a safe fallback when classification fails or confidence is too low.

    Args:
        case_id: The case identifier (used for logging).
        reason: Human-readable reason for using the fallback.

    Returns:
        RoutingDecision with all domains selected and fallback_used=True.

    Raises:
        None.
    """
    logger.warning("Case %s: using all-domains fallback — %s", case_id, reason)
    return RoutingDecision(
        domains_selected=ALL_DOMAINS[:],
        routing_confidence=0.0,
        matched_keywords={d: [] for d in ALL_DOMAINS},
        routing_reason=f"Fallback to all domains: {reason}",
        fallback_used=True,
    )
