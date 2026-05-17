# SKILL: Support Case Domain Classifier

## What I can do
Classify a support case into one or more domain categories using keyword
matching + Claude-based semantic classification for ambiguous cases.

## Two-stage classification

**Stage 1 — Keyword matching (fast, no API call):**
Check case title + description + system_module against keyword lists
per domain (defined in `config/settings.py` under `DOMAIN_KEYWORDS`).
If 1+ domains match with confidence >= 0.70: return immediately without
calling Claude.

Confidence scoring:
- Base score: 0.50 for any keyword hit
- Each additional unique keyword hit adds 0.10
- Saturates at 1.0 (5+ unique keyword hits)

**Stage 2 — Claude semantic classification (API call, only when needed):**
Used when: keyword matching finds 0 domains OR max domain confidence < 0.70.
Claude reads the full case and returns domain list + routing reason + confidence.

## How to use me
```python
from skills.case_classifier import classify_case
result: RoutingDecision = classify_case(
    case: SupportCase,
    max_domains: int = 3
) -> RoutingDecision
```

RoutingDecision fields:
  - domains_selected: list[str]          (1–3 domain names)
  - routing_confidence: float            (0.0–1.0)
  - matched_keywords: dict[str, list]    (domain → matched keywords)
  - routing_reason: str                  (human-readable explanation)
  - fallback_used: bool                  (True if all-domains fallback triggered)

## Domain list
compliance, voucher, certification, billing, data, config

## Failure modes
- Empty case description: returns all 6 domains with fallback_used=True
- Claude API error during Stage 2: falls back to all 6 domains, logs warning
- All keyword confidence < 0.70: triggers Stage 2

## Routing rules enforced
- Maximum domains selected: MAX_PARALLEL_AGENTS (default 3)
- Domains sorted by confidence score descending
- If fallback_used is True: all 6 domains returned regardless of max_domains
