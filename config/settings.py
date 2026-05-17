# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Configuration settings for the Support Ticket Triage Supervisor.

Defines domain keyword lists, model configuration, confidence thresholds,
priority assignment rules, and effort estimation heuristics.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Claude API configuration
# ---------------------------------------------------------------------------

CLAUDE_MODEL = "claude-sonnet-4-6"
CLAUDE_MAX_TOKENS = 4096           # worker agents
SUPERVISOR_MAX_TOKENS = 8192       # supervisor assembly (synthesizes all findings)

# ---------------------------------------------------------------------------
# Domain keyword lists (used by case_classifier for Stage 1 keyword matching)
# ---------------------------------------------------------------------------

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "compliance": [
        "income limit",
        "AMI",
        "ami",
        "rent calculation",
        "income verification",
        "over income",
        "over-income",
        "student rule",
        "asset",
        "TIC",
        "tic",
        "certification",
        "income limit",
        "income qualified",
        "household income",
        "gross income",
        "passbook rate",
        "imputed income",
        "next available unit",
        "LIHTC",
        "HOME",
        "HUD",
        "Section 42",
        "restricted rent",
        "utility allowance",
        "gross rent",
    ],
    "voucher": [
        "HAP",
        "hap",
        "voucher",
        "HCV",
        "hcv",
        "payment standard",
        "HAP contract",
        "hap contract",
        "OARQ",
        "oarq",
        "special claim",
        "repayment agreement",
        "housing assistance payment",
        "HAP amount",
        "voucher payment",
        "owner payment",
        "project-based",
        "section 8",
    ],
    "certification": [
        "recertification",
        "annual cert",
        "move-in",
        "move in",
        "interim",
        "50058",
        "50059",
        "CTCAC form",
        "ctcac form",
        "certification workflow",
        "cert workflow",
        "annual recertification",
        "initial certification",
        "move-out",
        "move out",
        "anniversary date",
        "effective date",
        "cert overdue",
        "certification overdue",
    ],
    "billing": [
        "invoice",
        "charge",
        "billing",
        "subscription",
        "fee",
        "refund",
        "credit",
        "payment",
        "overcharge",
        "undercharge",
        "discrepancy",
        "reconciliation",
        "financial",
        "amount due",
        "overpaid",
        "underpaid",
    ],
    "data": [
        "import",
        "migration",
        "bulk",
        "export",
        "XML",
        "xml",
        "NAHMA",
        "nahma",
        "data loss",
        "duplicate",
        "sync",
        "API",
        "api",
        "bulk import",
        "bulk upload",
        "data migration",
        "historical data",
        "legacy system",
        "schema",
        "field mapping",
        "column mapping",
    ],
    "config": [
        "setup",
        "configuration",
        "settings",
        "permissions",
        "access",
        "role",
        "user account",
        "integration",
        "admin",
        "locked out",
        "access denied",
        "permission denied",
        "user management",
        "role assignment",
        "system settings",
        "API key",
        "api key",
        "endpoint",
        "maintenance window",
    ],
}

# ---------------------------------------------------------------------------
# Classification thresholds
# ---------------------------------------------------------------------------

# Minimum keyword match confidence to use Stage 1 result without Stage 2
KEYWORD_CONFIDENCE_THRESHOLD: float = 0.70

# Minimum confidence a finding must have to be included in the final report
FINDING_CONFIDENCE_FLOOR: float = 0.50

# Confidence below which a finding triggers an escalation flag
ESCALATION_CONFIDENCE_THRESHOLD: float = 0.65

# Maximum number of domain agents to invoke per case (token budget)
MAX_PARALLEL_AGENTS: int = 3

# ---------------------------------------------------------------------------
# Priority rules (used by supervisor_assemble_node and case_classifier)
# ---------------------------------------------------------------------------

PRIORITY_P1_CONDITIONS: list[str] = [
    "regulatory risk",
    "data loss",
    "noncompliance",
    "more than 100 tenants",
    "100+ tenants",
    "LIHTC compliance",
    "IRS reporting",
    "HUD reporting",
]

PRIORITY_P2_CONDITIONS: list[str] = [
    "workflow blocked",
    "multiple users",
    "financial discrepancy",
    "HAP payment blocked",
    "certification blocked",
]

# ---------------------------------------------------------------------------
# Effort estimation heuristics (approximate hour ranges)
# ---------------------------------------------------------------------------

EFFORT_THRESHOLDS: dict[str, tuple[float, float]] = {
    "XS": (0.0, 2.0),
    "S": (2.0, 4.0),
    "M": (4.0, 8.0),
    "L": (8.0, 24.0),  # 1–3 days
    "XL": (24.0, float("inf")),  # > 3 days
}

# ---------------------------------------------------------------------------
# Attachment domain relevance hints
# Helps supervisor filter attachments before sending to worker agents.
# ---------------------------------------------------------------------------

ATTACHMENT_DOMAIN_HINTS: dict[str, list[str]] = {
    "compliance": ["tic", "income", "ami", "certification", "lihtc", "hud"],
    "voucher": ["hap", "voucher", "hcv", "payment", "oarq"],
    "certification": ["cert", "50058", "50059", "recert", "workflow"],
    "billing": ["invoice", "billing", "payment", "charge"],
    "data": ["import", "export", "xml", "migration", "nahma", "csv"],
    "config": ["config", "settings", "permissions", "access", "role"],
}

# ---------------------------------------------------------------------------
# All 6 domain names (canonical list for fallback routing)
# ---------------------------------------------------------------------------

ALL_DOMAINS: list[str] = [
    "compliance",
    "voucher",
    "certification",
    "billing",
    "data",
    "config",
]

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------

OUTPUTS_DIR: str = "outputs"
STATE_DIR: str = "state"
CHECKPOINT_DB: str = "state/triage.db"
