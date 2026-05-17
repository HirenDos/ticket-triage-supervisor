# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Shared parsing utilities for extracting structured JSON from Claude API responses.
"""

from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)


def extract_json(text: str) -> dict:
    """
    Robustly extract a JSON object from Claude's raw response text.

    Tries three strategies in order:
      1. Direct parse — Claude returned clean JSON with no surrounding text.
      2. Strip markdown fences — handles ```json ... ``` or ``` ... ``` blocks.
      3. Regex outermost-brace extraction — handles JSON embedded in prose.

    Args:
        text: Raw text string from a Claude API response.

    Returns:
        Parsed dict from the first strategy that produces valid JSON.

    Raises:
        json.JSONDecodeError: If all three strategies fail to produce valid JSON.
    """
    # Strategy 1: direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 2: strip markdown fences
    fence_match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", text)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    # Strategy 3: extract outermost { ... } block
    brace_match = re.search(r"\{[\s\S]+\}", text)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    raise json.JSONDecodeError(
        f"Could not extract valid JSON from Claude response. First 300 chars: {text[:300]}",
        text,
        0,
    )


def check_truncation(response, context: str = "") -> None:
    """
    Raise a clear RuntimeError if Claude's response was cut off due to max_tokens.

    Args:
        response: The Anthropic Message response object.
        context: Human-readable label for which call was truncated (for the error message).

    Returns:
        None.

    Raises:
        RuntimeError: If stop_reason is "max_tokens".
    """
    if response.stop_reason == "max_tokens":
        label = f" ({context})" if context else ""
        raise RuntimeError(
            f"Claude response truncated{label} — stop_reason=max_tokens. "
            "Increase the relevant MAX_TOKENS constant in config/settings.py."
        )
