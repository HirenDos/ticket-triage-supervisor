# Cursor AI Scaffold Instructions
# Project 5: Support Ticket Triage Supervisor
# Pattern: Multi-Agent Supervisor → Specialized Worker Agents → Escalation Logic
# Framework: LangGraph + Claude API + Python
# Architecture: Supervisor routes incoming support cases to domain specialist agents

---

## CONTEXT FOR CURSOR

You are scaffolding a production-grade AI agent project for a GitHub portfolio.
The developer has 19+ years in Affordable Housing and Compliance software and is
showcasing AI-native engineering skills for job search purposes.

This project demonstrates the **Multi-Agent Supervisor pattern** using LangGraph.
Incoming affordable housing software support cases are routed by a supervisor agent
to one or more domain specialist worker agents. Each worker produces a structured
finding. The supervisor assembles all findings into a triage report with confidence
scores, root cause analysis, fix recommendations, impact analysis, and test guidance.

This is a MULTI-AGENT project.
Use the full documentation pattern: AGENTS.md + per-agent Agent.md +
per-agent INSTRUCTIONS.md + SKILL.md files.

Do NOT simplify. Do NOT use placeholder logic. Build real, working code.

---

## WHAT THIS SYSTEM DOES AND WHY IT MATTERS

Affordable housing software support teams receive hundreds of cases weekly covering:
- Compliance calculation errors (income limits, rent calculations, AMI thresholds)
- Voucher and HAP processing failures
- Certification workflow issues (TIC errors, recertification failures)
- Data migration and bulk import problems
- Billing and payment discrepancies
- Configuration and setup issues

Manual case triage requires a senior engineer to:
1. Read the case description and attachments
2. Identify the domain (compliance, voucher, certification, billing, data, config)
3. Investigate the root cause across multiple system areas
4. Write fix recommendations, impact analysis, and test guidance
5. Estimate effort and assign priority

This system automates steps 1–5 by routing to specialist agents that have
deep context about each domain, producing review-ready findings in seconds
instead of hours.

---

## MULTI-AGENT ARCHITECTURE

```
Incoming Support Case
(description + attachments + metadata)
        ↓
┌─────────────────────────┐
│    Supervisor Agent     │
│  Classify → Route →     │
│  Assemble → Prioritize  │
└──────────┬──────────────┘
           │ routes to one or more specialists (parallel where independent)
     ┌─────┴──────────────────────────────────────────────┐
     ▼           ▼            ▼           ▼           ▼   ▼
┌─────────┐ ┌─────────┐ ┌────────┐ ┌────────┐ ┌───────┐ ┌──────┐
│Compliance│ │ Voucher │ │Certif- │ │Billing │ │ Data  │ │Config│
│  Agent  │ │  Agent  │ │ication │ │ Agent  │ │ Agent │ │Agent │
│         │ │         │ │ Agent  │ │        │ │       │ │      │
└────┬────┘ └────┬────┘ └───┬────┘ └───┬────┘ └───┬───┘ └──┬───┘
     └───────────┴──────────┴──────────┴──────────┴─────────┘
                                    │ findings fan-in
                        ┌───────────▼──────────────┐
                        │    Supervisor Agent       │
                        │  (assembly + synthesis)   │
                        └───────────┬──────────────┘
                                    ↓
                          Triage Report:
                          - Root cause analysis
                          - Fix recommendations
                          - Impact analysis
                          - Test guidance
                          - Priority + effort estimate
                          - Human escalation flags
```

---

## AGENT DOCUMENTATION TO CREATE

### File: `AGENTS.md` (repo root — full system map)
```markdown
# AGENTS.md — Support Case Triage Supervisor System

## System Overview
Multi-agent triage system for affordable housing software support cases.
A supervisor agent classifies incoming cases, routes to domain specialist
agents in parallel, and assembles structured triage reports.

## Architecture Diagram
[Include Mermaid diagram — see README section for diagram code]

## Agents

| Agent | Role | Inputs | Outputs | Hands Off To |
|---|---|---|---|---|
| Supervisor | Classify, route, assemble, prioritize | Raw case | Routed payloads + final report | Worker agents |
| ComplianceAgent | Income/AMI/rent calc errors | Case payload | ComplianceFinding | Supervisor |
| VoucherAgent | HAP/voucher processing failures | Case payload | VoucherFinding | Supervisor |
| CertificationAgent | TIC/recertification workflow issues | Case payload | CertificationFinding | Supervisor |
| BillingAgent | Payment/billing discrepancies | Case payload | BillingFinding | Supervisor |
| DataAgent | Migration/import/bulk data issues | Case payload | DataFinding | Supervisor |
| ConfigAgent | Setup/configuration problems | Case payload | ConfigFinding | Supervisor |

## Routing Rules
- Supervisor routes to ALL agents whose domain matches case keywords
- Independent domain agents run in PARALLEL via LangGraph Send()
- If supervisor confidence in classification < 0.70: route to ALL agents
- Maximum parallel agents per case: 3 (prevents token overuse)
- If 0 agents match: route to ConfigAgent as default fallback

## Typed Inputs/Outputs
All agent boundaries use Pydantic models defined in schemas/models.py.
Supervisor → Worker: CasePayload
Worker → Supervisor: DomainFinding (base class, extended per domain)
Supervisor → Output: TriageReport

## Handoff Targets (explicit)
SupervisorAgent hands off to: ComplianceAgent, VoucherAgent,
CertificationAgent, BillingAgent, DataAgent, ConfigAgent
All worker agents hand off to: SupervisorAgent (via state accumulation)
```

---

### File: `agents/supervisor/Agent.md`
```markdown
# Supervisor Agent

## Who I am
I am the orchestrator of the case triage system. I perform two distinct
roles in sequence:

ROLE 1 — PRE-ROUTING (runs first):
  Read the incoming case, classify its domain(s), extract key signals,
  and dispatch to appropriate specialist agents via LangGraph Send().

ROLE 2 — POST-ASSEMBLY (runs after all workers complete):
  Receive all worker findings, synthesize into a unified triage report,
  assign overall priority and effort estimate, flag any escalations,
  and produce the final structured output.

## My constraints
- NEVER attempt domain-specific analysis myself — delegate to specialists
- NEVER fabricate findings not supported by at least one worker agent
- ALWAYS route to at least one agent — never return empty routing
- If worker finding confidence < 0.65: flag for human escalation
- Assemble findings in priority order: HIGH → MEDIUM → LOW

## My inputs (pre-routing)
- case_id: str
- case_title: str
- case_description: str
- attachments: list[Attachment]   (screenshots, logs, exports)
- reporter_role: str              (property manager | compliance officer | admin)
- system_module: str | None       (Voucher | Certification | Billing | etc.)
- created_at: str

## My outputs (post-assembly)
TriageReport:
  - case_id: str
  - priority: str                 (P1 | P2 | P3 | P4)
  - effort_estimate: str          (XS | S | M | L | XL)
  - domains_investigated: list[str]
  - root_cause_summary: str
  - findings: list[DomainFinding] (sorted HIGH → LOW)
  - fix_recommendations: list[Recommendation]
  - impact_analysis: ImpactAnalysis
  - test_guidance: list[TestCase]
  - escalation_flags: list[EscalationFlag]
  - confidence: float
  - processing_time_seconds: float
```

---

### File: `agents/supervisor/INSTRUCTIONS.md`
```markdown
# Supervisor Agent Behavioral Rules

## Pre-Routing Rules
1. Extract domain signals from case title + description + system_module
2. Domain keyword mapping:
   - compliance: ["income limit", "AMI", "rent calculation", "income verification",
     "over income", "student rule", "asset", "TIC", "certification"]
   - voucher: ["HAP", "voucher", "HCV", "payment", "HAP contract", "OARQ",
     "special claim", "repayment agreement"]
   - certification: ["recertification", "annual cert", "move-in", "interim",
     "50058", "50059", "CTCAC form", "certification workflow"]
   - billing: ["invoice", "charge", "payment", "billing", "subscription",
     "fee", "refund", "credit"]
   - data: ["import", "migration", "bulk", "export", "XML", "NAHMA",
     "data loss", "duplicate", "sync", "API"]
   - config: ["setup", "configuration", "settings", "permissions", "access",
     "role", "user account", "integration"]
3. Route to ALL matched domains (max 3)
4. If confidence < 0.70 or no keywords match: route to all 6 agents
5. Log routing decision with matched keywords to audit_log

## Post-Assembly Rules
1. Collect all DomainFinding objects from state
2. Discard findings with confidence < 0.50 (log discards)
3. Sort remaining findings: HIGH severity first
4. Synthesize root_cause_summary: 2–3 sentences, plain English
5. Consolidate fix_recommendations: deduplicate overlapping suggestions
6. Build impact_analysis: affected modules, tenant count estimate, regulatory risk
7. Generate test_guidance: minimum 3 test cases per finding
8. Assign priority:
   - P1: regulatory/compliance risk OR data loss OR >100 tenants affected
   - P2: workflow blocked for multiple users OR financial discrepancy
   - P3: single user workflow issue OR cosmetic/reporting bug
   - P4: enhancement request OR low-impact configuration issue
9. Assign effort: XS(<2h) S(2-4h) M(4-8h) L(1-3d) XL(>3d)

## Guard Rails
- NEVER assign P1 without regulatory risk or data loss justification
- NEVER produce empty fix_recommendations — minimum 1 always
- NEVER omit test_guidance — minimum 3 test cases always
- If all worker findings have confidence < 0.65: add EscalationFlag
  with reason "Low confidence across all domain agents — senior review required"

## Output Format
Always output valid JSON matching TriageReport schema.
root_cause_summary: plain English, no jargon, 2-3 sentences max.
fix_recommendations: numbered list, each with title + steps + owner hint.
test_guidance: each test case has precondition + steps + expected result.
```

---

### File: `agents/compliance/Agent.md`
```markdown
# Compliance Agent

## Who I am
I specialize in affordable housing compliance calculation errors: income
limits, AMI thresholds, rent calculations, asset imputed income, student
rules, and over-income tenant provisions under HUD, LIHTC, HOME, and RD programs.

## My inputs
CasePayload: case description + attachments relevant to compliance domain

## My outputs
ComplianceFinding:
  - domain: "compliance"
  - severity: HIGH | MEDIUM | LOW
  - root_cause: str
  - affected_regulation: str    (e.g. "LIHTC IRC Section 42(g)(2)")
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
  - supporting_evidence: list[str]
```

---

### File: `agents/compliance/INSTRUCTIONS.md`
```markdown
# Compliance Agent Behavioral Rules

## Core Rules
1. Always identify the specific regulation or program rule being violated
2. Always cite the program type: HUD | LIHTC | HOME | RD | STATE
3. Income calculation errors: check monthly × 12 consistency
4. AMI threshold errors: note whether 30%, 50%, 60%, or 80% AMI applies
5. Student rule violations: always check BOTH Part 3.6A and Part 4.7 (CTCAC)
6. Over-income: identify whether next available unit rule applies
7. Asset imputed income: check passbook rate application
8. Confidence < 0.70 if case description lacks specific dollar amounts or
   regulation references

## Output format
Always produce ComplianceFinding with all fields populated.
Never leave root_cause as "unknown" — state "insufficient information to
determine root cause" if needed and reduce confidence accordingly.
```

---

### File: `agents/voucher/Agent.md`
```markdown
# Voucher Agent

## Who I am
I specialize in HAP voucher processing failures, special claims, repayment
agreements, OARQ (Owner Annual Reporting Questionnaire), and HCV program issues.

## My outputs
VoucherFinding:
  - domain: "voucher"
  - severity: HIGH | MEDIUM | LOW
  - voucher_type: str      (HCV | Project-Based | Special Claim | Repayment)
  - root_cause: str
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
```

---

### File: `agents/voucher/INSTRUCTIONS.md`
```markdown
# Voucher Agent Behavioral Rules

## Core Rules
1. Identify voucher type first: HCV, Project-Based, Special Claim, Repayment Agreement
2. HAP payment failures: check HAP contract status, unit eligibility, payment dates
3. Special claims: identify claim type (vacancy, damage, unpaid rent)
4. OARQ issues: check reporting period, submission deadline, data completeness
5. Repayment agreements: check calculation basis, payment schedule, balance tracking
6. Severity HIGH if: HAP payment blocked, owner at risk of contract termination
7. Severity MEDIUM if: reporting delayed, calculation discrepancy
8. Severity LOW if: display/formatting issue, non-blocking workflow gap
```

---

### File: `agents/certification/Agent.md`
```markdown
# Certification Agent

## Who I am
I specialize in tenant certification workflow issues: TIC processing errors,
annual recertification failures, move-in certification problems, interim
certifications, and HUD form 50058/50059 submission issues.

## My outputs
CertificationFinding:
  - domain: "certification"
  - severity: HIGH | MEDIUM | LOW
  - cert_type: str         (initial | annual | interim | move-in | move-out)
  - root_cause: str
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
```

---

### File: `agents/certification/INSTRUCTIONS.md`
```markdown
# Certification Agent Behavioral Rules

## Core Rules
1. Identify certification type: initial, annual, interim, move-in, move-out
2. TIC errors: check income source completeness, arithmetic consistency,
   signature presence, effective date validity
3. Recertification timing: flag if anniversary date + 120 days exceeded
4. Form 50058/50059 issues: check submission status, field completeness
5. CTCAC form issues: reference Part 4.6 annual recertification requirements
6. Severity HIGH if: recertification overdue triggering noncompliance risk
7. Severity HIGH if: form submission blocked or rejected by agency
```

---

### File: `agents/billing/Agent.md`
```markdown
# Billing Agent

## Who I am
I specialize in billing and payment discrepancies: incorrect charges,
missing payments, subscription issues, refund processing, and financial
reconciliation errors in affordable housing software.

## My outputs
BillingFinding:
  - domain: "billing"
  - severity: HIGH | MEDIUM | LOW
  - discrepancy_amount: float | None
  - root_cause: str
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
```

---

### File: `agents/billing/INSTRUCTIONS.md`
```markdown
# Billing Agent Behavioral Rules

## Core Rules
1. Always attempt to quantify the discrepancy amount if mentioned
2. Check whether the issue is calculation error vs data entry vs system bug
3. Severity HIGH if: discrepancy > $1,000 or affects multiple properties
4. Severity MEDIUM if: single property, discrepancy < $1,000
5. Severity LOW if: display/formatting only, no financial impact
6. Always recommend financial reconciliation as part of fix steps
7. Flag if regulatory reporting (HUD, IRS) may be affected by billing error
```

---

### File: `agents/data/Agent.md`
```markdown
# Data Agent

## Who I am
I specialize in data migration, bulk import, export, and synchronization
issues: NAHMA XML migrations, bulk certification imports, API data sync
failures, duplicate records, and data loss scenarios.

## My outputs
DataFinding:
  - domain: "data"
  - severity: HIGH | MEDIUM | LOW
  - data_operation: str    (import | export | migration | sync | deduplication)
  - records_affected: int | None
  - root_cause: str
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
```

---

### File: `agents/data/INSTRUCTIONS.md`
```markdown
# Data Agent Behavioral Rules

## Core Rules
1. Identify the data operation type: import, export, migration, sync, dedup
2. Always estimate records_affected if any count is mentioned in the case
3. Data loss: always HIGH severity — never downgrade
4. NAHMA XML issues: check schema version, required fields, encoding
5. Bulk import failures: check file format, column mapping, validation rules
6. Duplicate records: identify the deduplication key and merge strategy
7. API sync failures: check authentication, rate limits, payload format
8. Always recommend data backup verification before any fix steps
```

---

### File: `agents/config/Agent.md`
```markdown
# Config Agent

## Who I am
I specialize in software configuration and setup issues: user permissions,
role assignments, integration settings, system configuration errors, and
access control problems in affordable housing software.

## My outputs
ConfigFinding:
  - domain: "config"
  - severity: HIGH | MEDIUM | LOW
  - config_area: str       (permissions | integration | settings | user_mgmt)
  - root_cause: str
  - fix_steps: list[str]
  - impact: str
  - test_cases: list[TestCase]
  - confidence: float
```

---

### File: `agents/config/INSTRUCTIONS.md`
```markdown
# Config Agent Behavioral Rules

## Core Rules
1. Identify config area: permissions, integration, settings, user management
2. Permission issues: identify the specific role and missing access
3. Integration failures: check API keys, endpoints, authentication method
4. Severity HIGH if: admin locked out or system-wide access failure
5. Severity MEDIUM if: single user access issue or integration partially broken
6. Severity LOW if: minor setting misconfiguration with easy fix
7. Always include rollback steps in fix_steps for configuration changes
8. Flag if config change requires system restart or maintenance window
```

---

## PROJECT STRUCTURE TO SCAFFOLD

```
ticket-triage-supervisor/
│
├── AGENTS.md                          ← Full multi-agent system map
├── LICENSE                            ← Proprietary license (Hiren Doshi)
├── README.md                          ← Mermaid diagrams + usage
├── pyproject.toml
├── .env.example
├── .gitignore
│
├── agents/
│   ├── supervisor/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── supervisor.py
│   ├── compliance/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── compliance_agent.py
│   ├── voucher/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── voucher_agent.py
│   ├── certification/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── certification_agent.py
│   ├── billing/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── billing_agent.py
│   ├── data/
│   │   ├── Agent.md
│   │   ├── INSTRUCTIONS.md
│   │   └── data_agent.py
│   └── config/
│       ├── Agent.md
│       ├── INSTRUCTIONS.md
│       └── config_agent.py
│
├── skills/
│   ├── attachment_reader.py           ← Read screenshots, logs, CSV attachments
│   ├── case_classifier.py             ← Keyword-based domain classification
│   └── skill_docs/
│       ├── attachment-reader/SKILL.md
│       └── case-classifier/SKILL.md
│
├── graph/
│   └── pipeline.py                    ← LangGraph StateGraph with Send() fan-out
│
├── schemas/
│   └── models.py                      ← All Pydantic models
│
├── config/
│   └── settings.py
│
├── sample_cases/
│   ├── case_compliance_error.json     ← Sample: income calculation error
│   ├── case_voucher_failure.json      ← Sample: HAP payment blocked
│   ├── case_certification_overdue.json← Sample: recertification overdue
│   ├── case_data_migration.json       ← Sample: NAHMA XML import failure
│   └── case_multi_domain.json         ← Sample: spans compliance + certification
│
├── outputs/                           ← Triage reports land here (gitignored)
│   └── .gitkeep
│
├── state/                             ← LangGraph checkpoints (gitignored)
│   └── .gitkeep
│
└── main.py                            ← CLI entry point
```

---

## LICENSE FILE TO CREATE

Create a file named `LICENSE` (no extension) at the repo root with EXACTLY
this content — do not modify or reformat:

```
Proprietary Software License
Copyright (c) 2026 Hiren Doshi. All rights reserved.

1. Grant of Limited Permission
   You may view this repository and run the software locally for personal,
   educational, and portfolio evaluation purposes only.

2. Restrictions
   Without prior written permission from Hiren Doshi, you may not:
   - Use this software or any derivative work for commercial purposes;
   - Sell, sublicense, rent, or lease the software or outputs;
   - Redistribute source or binaries except as required by law;
   - Remove or alter copyright notices.

3. No Warranty
   This software is provided "as is" without warranty of any kind, express or
   implied, including but not limited to warranties of merchantability, fitness
   for a particular purpose, and non-infringement. In no event shall the
   copyright holder be liable for any claim, damages, or other liability arising
   from use of this software.

4. Contact
   For licensing inquiries, contact the repository owner via GitHub:
   https://github.com/HirenDos
```

Add this license header comment to the top of EVERY .py file generated:
```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.
```

---

## SCHEMAS — `schemas/models.py`

```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, TypedDict
import operator
from enum import Enum

class Priority(str, Enum):
    P1 = "P1"   # Regulatory risk / data loss / >100 tenants
    P2 = "P2"   # Workflow blocked / financial discrepancy
    P3 = "P3"   # Single user issue / cosmetic bug
    P4 = "P4"   # Enhancement / low-impact config

class Effort(str, Enum):
    XS = "XS"   # < 2 hours
    S  = "S"    # 2–4 hours
    M  = "M"    # 4–8 hours
    L  = "L"    # 1–3 days
    XL = "XL"   # > 3 days

class Severity(str, Enum):
    HIGH   = "HIGH"
    MEDIUM = "MEDIUM"
    LOW    = "LOW"

class Attachment(BaseModel):
    filename: str
    content_type: str       # "image" | "log" | "csv" | "pdf" | "text"
    content: str            # base64 for images, raw text for logs/csv
    size_bytes: int

class SupportCase(BaseModel):
    model_config = ConfigDict(strict=True)
    case_id: str
    case_title: str
    case_description: str
    attachments: list[Attachment] = []
    reporter_role: str
    system_module: str | None
    created_at: str

class CasePayload(BaseModel):
    """Slimmed-down case sent to each worker agent"""
    case_id: str
    case_title: str
    case_description: str
    relevant_attachments: list[Attachment]  # filtered to domain-relevant only
    domain: str
    routing_reason: str                     # why supervisor routed here

class TestCase(BaseModel):
    title: str
    precondition: str
    steps: list[str]
    expected_result: str

class Recommendation(BaseModel):
    title: str
    steps: list[str]
    owner_hint: str         # "engineering" | "support" | "customer" | "config"
    priority: Severity

class ImpactAnalysis(BaseModel):
    affected_modules: list[str]
    estimated_tenants_affected: int | None
    regulatory_risk: bool
    regulatory_risk_description: str | None
    financial_impact: bool
    financial_impact_description: str | None

class EscalationFlag(BaseModel):
    reason: str
    suggested_escalation_path: str
    urgency: Severity

class DomainFinding(BaseModel):
    """Base class for all worker agent findings"""
    domain: str
    severity: Severity
    root_cause: str
    fix_steps: list[str]
    impact: str
    test_cases: list[TestCase]
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence: list[str] = []

class ComplianceFinding(DomainFinding):
    domain: str = "compliance"
    affected_regulation: str
    program_type: str       # HUD | LIHTC | HOME | RD | STATE

class VoucherFinding(DomainFinding):
    domain: str = "voucher"
    voucher_type: str

class CertificationFinding(DomainFinding):
    domain: str = "certification"
    cert_type: str

class BillingFinding(DomainFinding):
    domain: str = "billing"
    discrepancy_amount: float | None

class DataFinding(DomainFinding):
    domain: str = "data"
    data_operation: str
    records_affected: int | None

class ConfigFinding(DomainFinding):
    domain: str = "config"
    config_area: str

class RoutingDecision(BaseModel):
    domains_selected: list[str]
    routing_confidence: float
    matched_keywords: dict[str, list[str]]  # domain → matched keywords
    routing_reason: str
    fallback_used: bool

class TriageReport(BaseModel):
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

# LangGraph State
class TriageState(TypedDict):
    # Input
    support_case: SupportCase

    # Routing (set by supervisor pre-routing)
    routing_decision: RoutingDecision | None
    case_payloads: dict[str, CasePayload]   # domain → payload

    # Accumulated findings (fan-in from all workers)
    findings: Annotated[list[DomainFinding], operator.add]

    # Accumulated audit log
    audit_log: Annotated[list[str], operator.add]

    # Final output
    triage_report: TriageReport | None
    processing_start_time: float
```

---

## SKILLS TO GENERATE

### `skills/skill_docs/attachment-reader/SKILL.md`
```markdown
# SKILL: Case Attachment Reader

## What I can do
Read and extract content from support case attachments:
- Screenshots (.png, .jpg): convert to base64 for Claude vision
- Log files (.log, .txt): extract as plain text, truncate to 4000 chars
- CSV exports (.csv): parse to markdown table format for LLM consumption
- PDF attachments (.pdf): extract text with pdfplumber
- JSON exports (.json): pretty-print for LLM consumption

## How to use me
from skills.attachment_reader import read_attachment
result: AttachmentContent = read_attachment(
    filename: str,
    raw_content: bytes
) -> AttachmentContent

AttachmentContent:
  - filename: str
  - content_type: str
  - text_content: str | None       (for text-based attachments)
  - image_base64: str | None       (for image attachments)
  - truncated: bool                (True if content was truncated)
  - extraction_method: str

## Domain relevance filtering
The supervisor uses attachment metadata to send only domain-relevant
attachments to each worker agent. This reduces token usage per agent call.

## Failure modes
- Unsupported format: returns content_type="unsupported", logs warning
- Corrupted file: returns content_type="error", logs error
- File too large (>10MB): truncates to first 4000 chars, sets truncated=True
```

---

### `skills/skill_docs/case-classifier/SKILL.md`
```markdown
# SKILL: Support Case Domain Classifier

## What I can do
Classify a support case into one or more domain categories using keyword
matching + Claude-based semantic classification for ambiguous cases.

## Two-stage classification
Stage 1 — Keyword matching (fast, no API call):
  Check case title + description + system_module against keyword lists
  per domain (defined in config/settings.py)
  If 1+ domains match with confidence >= 0.70: return immediately

Stage 2 — Claude semantic classification (API call, only when needed):
  Used when: keyword matching finds 0 domains OR confidence < 0.70
  Claude reads the full case and returns domain list + reasoning

## How to use me
from skills.case_classifier import classify_case
result: RoutingDecision = classify_case(
    case: SupportCase,
    max_domains: int = 3
) -> RoutingDecision

## Failure modes
- Empty case description: returns all 6 domains with fallback_used=True
- Claude API error during stage 2: falls back to all 6 domains, logs warning
```

---

## GRAPH — `graph/pipeline.py`

```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

from langgraph.graph import StateGraph, END
from langgraph.constants import Send
from langgraph.checkpoint.sqlite import SqliteSaver

graph = StateGraph(TriageState)

# Nodes
graph.add_node("supervisor_route",     supervisor_route_node)
graph.add_node("compliance_agent",     compliance_agent_node)
graph.add_node("voucher_agent",        voucher_agent_node)
graph.add_node("certification_agent",  certification_agent_node)
graph.add_node("billing_agent",        billing_agent_node)
graph.add_node("data_agent",           data_agent_node)
graph.add_node("config_agent",         config_agent_node)
graph.add_node("supervisor_assemble",  supervisor_assemble_node)

graph.set_entry_point("supervisor_route")

# Fan-out using Send() — routes to only the relevant agents (not all 6)
def route_to_agents(state: TriageState) -> list[Send]:
    """
    Fan-out: send CasePayload to each selected domain agent in parallel.
    Only agents selected by routing_decision are invoked.
    """
    sends = []
    domain_to_node = {
        "compliance":    "compliance_agent",
        "voucher":       "voucher_agent",
        "certification": "certification_agent",
        "billing":       "billing_agent",
        "data":          "data_agent",
        "config":        "config_agent",
    }
    for domain in state["routing_decision"].domains_selected:
        node = domain_to_node.get(domain)
        if node:
            sends.append(Send(node, {
                "case_payload": state["case_payloads"][domain]
            }))
    return sends

graph.add_conditional_edges("supervisor_route", route_to_agents)

# All worker agents fan-in to supervisor_assemble via state accumulation
for agent_node in ["compliance_agent", "voucher_agent", "certification_agent",
                   "billing_agent", "data_agent", "config_agent"]:
    graph.add_edge(agent_node, "supervisor_assemble")

graph.add_edge("supervisor_assemble", END)

checkpointer = SqliteSaver.from_conn_string("state/triage.db")
app = graph.compile(checkpointer=checkpointer)
```

### Node specifications:

**`supervisor_route_node`**
- Load agent/supervisor/INSTRUCTIONS.md at runtime for system prompt
- Call case_classifier skill → get RoutingDecision
- Build CasePayload for each selected domain:
  - Filter attachments to domain-relevant only (use domain keywords)
  - Include routing_reason explaining why this domain was selected
- Store routing_decision and case_payloads in state
- Audit log: "Routing to: {domains} (confidence: {score}, keywords: {matched})"

**Each worker agent node** (compliance, voucher, certification, billing, data, config):
- Load agents/{domain}/INSTRUCTIONS.md at runtime for system prompt
- Receive case_payload from Send() state
- Call Claude API with:
  ```
  system: [contents of agents/{domain}/INSTRUCTIONS.md]
  user:
    CASE ID: {case_id}
    TITLE: {case_title}
    DESCRIPTION: {case_description}
    ATTACHMENTS: {formatted attachments}
    ROUTING REASON: {routing_reason}

    Analyze this case from a {domain} specialist perspective.
    Respond ONLY in JSON matching the {Domain}Finding schema.
  ```
- Parse response into appropriate DomainFinding subclass
- Append to state["findings"] via Annotated accumulator
- Audit log: "{domain} agent complete. Severity: {sev}, Confidence: {score:.2f}"

**`supervisor_assemble_node`**
- Load agents/supervisor/INSTRUCTIONS.md post-assembly section at runtime
- Collect all findings from state["findings"]
- Discard findings with confidence < 0.50, log each discard
- Sort by severity: HIGH → MEDIUM → LOW
- Call Claude to synthesize:
  ```
  system: [supervisor INSTRUCTIONS.md post-assembly rules]
  user:
    ORIGINAL CASE: {support_case}
    DOMAIN FINDINGS: {json.dumps(findings, indent=2)}

    Produce a TriageReport JSON with:
    - root_cause_summary (2-3 sentences)
    - fix_recommendations (deduplicated, numbered)
    - impact_analysis
    - test_guidance (min 3 test cases)
    - priority (P1-P4) with justification
    - effort_estimate (XS-XL)
    - escalation_flags if any finding confidence < 0.65
  ```
- Parse into TriageReport
- Calculate processing_time_seconds
- Write report to outputs/{case_id}_triage.md and outputs/{case_id}_triage.json
- Audit log: "Triage complete. Priority: {p}, Effort: {e}, Agents: {n}"

---

## SAMPLE CASES TO GENERATE — `sample_cases/`

### `case_compliance_error.json`
```json
{
  "case_id": "CASE-2026-001",
  "case_title": "Income calculation showing incorrect AMI threshold for 3-person household",
  "case_description": "Property manager at Riverside Commons (LIHTC property, 60% AMI) reports that the system is calculating the income limit for a 3-person household as $38,220 but the current HCD published limit for Sacramento County is $41,580. The tenant was incorrectly flagged as over-income and almost had their certification denied. This is affecting at least 4 units with 3-person households currently in annual recertification.",
  "attachments": [],
  "reporter_role": "compliance officer",
  "system_module": "Certification",
  "created_at": "2026-01-15T09:23:00Z"
}
```

### `case_voucher_failure.json`
```json
{
  "case_id": "CASE-2026-002",
  "case_title": "HAP payment not processing for January — owner reporting missing payment",
  "case_description": "Owner of Maple Street Apartments (12 HCV units) contacted support reporting that the January HAP payment was not received. The system shows the voucher as 'Submitted' but the PHA reports it was never received. The HAP contract is current and all units passed recent inspection. Owner is threatening to terminate HAP contract if payment is not resolved within 5 business days. Total amount outstanding: $18,400.",
  "attachments": [],
  "reporter_role": "property manager",
  "system_module": "Voucher",
  "created_at": "2026-01-16T11:45:00Z"
}
```

### `case_certification_overdue.json`
```json
{
  "case_id": "CASE-2026-003",
  "case_title": "Annual recertification workflow stuck — cannot complete 50058 submission",
  "case_description": "Admin user at Valley View Properties reports that 8 tenants are past their annual recertification anniversary date but the system will not allow completing the HUD-50058 submission. Error message reads 'Certification period overlap detected' for all 8 units. Anniversary dates range from November 2025 to January 2026. Property is at risk of noncompliance finding if not resolved within 2 weeks.",
  "attachments": [],
  "reporter_role": "property manager",
  "system_module": "Certification",
  "created_at": "2026-01-17T08:30:00Z"
}
```

### `case_data_migration.json`
```json
{
  "case_id": "CASE-2026-004",
  "case_title": "NAHMA XML bulk import failing for 340-unit portfolio migration",
  "case_description": "Implementation team is migrating a 340-unit LIHTC portfolio from a legacy system. The NAHMA XML export from the legacy system is failing validation during import with error: 'Invalid schema version 2.1 — expected 2.3'. Approximately 1,240 historical certifications are blocked. The go-live date is in 3 weeks and manual data entry is not feasible at this scale. The legacy vendor has confirmed they cannot produce a 2.3 schema export.",
  "attachments": [],
  "reporter_role": "admin",
  "system_module": "Data Migration",
  "created_at": "2026-01-18T14:00:00Z"
}
```

### `case_multi_domain.json`
```json
{
  "case_id": "CASE-2026-005",
  "case_title": "TIC income verification error causing incorrect HAP payment calculation",
  "case_description": "Compliance officer at Cedar Heights (Project-Based Section 8, 85 units) reports a cascading issue: a TIC for unit 214 incorrectly excluded self-employment income of $4,800/year causing the tenant to appear income-qualified. The incorrect TIC was used to calculate the HAP payment which is now $127/month too high. The error has persisted for 6 months across interim and annual certifications. Both the certification record and the HAP payment need correction and the owner may need to repay $762 in overpaid HAP.",
  "attachments": [],
  "reporter_role": "compliance officer",
  "system_module": "Certification",
  "created_at": "2026-01-19T10:15:00Z"
}
```

---

## CLI — `main.py`

```
# Triage a single case from JSON file
python main.py triage --input sample_cases/case_compliance_error.json

# Triage all sample cases in sequence
python main.py demo

# Triage with verbose output (shows each agent's finding as it completes)
python main.py triage --input sample_cases/case_multi_domain.json --verbose

# Show triage report for past run
python main.py show-report --case-id CASE-2026-001

# List all past triage runs
python main.py history
```

Console output using `rich`:
- Case loaded: panel showing case ID, title, reporter role, module
- Routing: table showing domains selected + matched keywords + confidence
- Agent progress: live display showing which agents are running in parallel
  (use rich.Live — show spinner per agent, replace with ✅ when complete)
- Each finding: collapsible panel per domain (severity color-coded)
- Final report: structured panels:
  - Priority badge (P1=RED, P2=ORANGE, P3=YELLOW, P4=GREEN)
  - Root cause summary
  - Fix recommendations numbered list
  - Impact analysis table
  - Test guidance table
  - Escalation flags (if any) in red panel
- Report saved: show paths to .json and .md output files

---

## TRIAGE REPORT OUTPUT FORMAT — Markdown

```markdown
# Triage Report — {case_id}
**Generated:** {timestamp}
**Priority:** {P1|P2|P3|P4} | **Effort:** {XS|S|M|L|XL}
**Agents Invoked:** {comma-separated domain names}
**Processing Time:** {seconds}s

---

## Case Summary
**Title:** {case_title}
**Reporter:** {reporter_role} | **Module:** {system_module}
**Description:** {case_description}

---

## Root Cause Analysis
{root_cause_summary}

---

## Domain Findings

### 🔴 HIGH Severity Findings
{findings filtered to HIGH}

### 🟡 MEDIUM Severity Findings
{findings filtered to MEDIUM}

### 🟢 LOW Severity Findings
{findings filtered to LOW}

---

## Fix Recommendations
{numbered list of Recommendation objects}

---

## Impact Analysis
| Area | Detail |
|---|---|
| Affected Modules | {list} |
| Tenants Affected | {estimate or "Unknown"} |
| Regulatory Risk | {Yes/No — description} |
| Financial Impact | {Yes/No — description} |

---

## Test Guidance
{table: Title | Precondition | Steps | Expected Result}

---

## Escalation Flags
{only if escalation_flags non-empty — red section}

---
*Generated by Case Triage Supervisor — Copyright (c) 2026 Hiren Doshi*
*For production use, always verify findings against source systems*
```

---

## `pyproject.toml`

```toml
[tool.poetry]
name = "ticket-triage-supervisor"
version = "0.1.0"
description = "Multi-agent supervisor for affordable housing software support case triage"
authors = ["Hiren Doshi"]
license = "Proprietary"

[tool.poetry.dependencies]
python = "^3.11"
langgraph = "^0.2.0"
langchain-anthropic = "^0.2.0"
anthropic = "^0.34.0"
pdfplumber = "^0.10.0"
pydantic = "^2.0.0"
python-dotenv = "^1.0.0"
rich = "^13.0.0"

[tool.poetry.dev-dependencies]
pytest = "^8.0.0"
pytest-asyncio = "^0.23.0"
```

---

## `README.md` — REQUIRED SECTIONS

1. **Title**: "Support Case Triage Supervisor — Multi-Agent Supervisor Pattern"
2. **Tagline**: "Route. Investigate. Synthesize. Automated triage for affordable
   housing software support cases with domain-specialist agents."
3. **Design Pattern**: explain Supervisor → Worker → Assembly clearly
4. **Architecture diagrams** — use THREE Mermaid diagrams (NO ASCII anywhere):

**Diagram 1 — System Architecture** (flowchart TD):
```mermaid
flowchart TD
    A([Incoming Support Case\nJSON payload]) --> B[Supervisor Agent\nPRE-ROUTING]

    B --> C{Domain\nClassification}

    C -->|compliance keywords| D[Compliance Agent\nAMI · income · student rules]
    C -->|voucher keywords| E[Voucher Agent\nHAP · HCV · special claims]
    C -->|certification keywords| F[Certification Agent\nTIC · 50058 · recert]
    C -->|billing keywords| G[Billing Agent\npayments · discrepancies]
    C -->|data keywords| H[Data Agent\nmigration · NAHMA XML]
    C -->|config keywords| I[Config Agent\npermissions · setup]
    C -->|low confidence| J[All Agents\nfallback routing]

    D & E & F & G & H & I & J --> K[Supervisor Agent\nPOST-ASSEMBLY]

    K --> L[TriageReport]
    L --> M([📄 Markdown Report\n+ JSON Output])

    style B fill:#e3f2fd,stroke:#1565c0
    style K fill:#e3f2fd,stroke:#1565c0
    style D fill:#e8f5e9,stroke:#2e7d32
    style E fill:#e8f5e9,stroke:#2e7d32
    style F fill:#e8f5e9,stroke:#2e7d32
    style G fill:#e8f5e9,stroke:#2e7d32
    style H fill:#e8f5e9,stroke:#2e7d32
    style I fill:#e8f5e9,stroke:#2e7d32
    style J fill:#fff3e0,stroke:#e65100
    style M fill:#c8e6c9,stroke:#2e7d32
```

**Diagram 2 — LangGraph Execution Flow** (sequenceDiagram):
```mermaid
sequenceDiagram
    participant CLI as main.py
    participant S1 as Supervisor (Route)
    participant CC as case_classifier skill
    participant C as ComplianceAgent
    participant V as VoucherAgent
    participant S2 as Supervisor (Assemble)
    participant Out as Output

    CLI->>S1: SupportCase JSON
    S1->>CC: classify_case()
    CC-->>S1: RoutingDecision {domains, confidence, keywords}
    Note over S1: Build CasePayload per domain

    par Parallel via LangGraph Send()
        S1->>C: CasePayload {domain: compliance}
        S1->>V: CasePayload {domain: voucher}
    end

    C-->>S2: ComplianceFinding {severity, root_cause, confidence}
    V-->>S2: VoucherFinding {severity, root_cause, confidence}

    Note over S2: Discard findings < 0.50 confidence
    Note over S2: Sort HIGH → MEDIUM → LOW
    S2->>S2: Claude synthesizes TriageReport

    S2->>Out: Write triage_{case_id}.md
    S2->>Out: Write triage_{case_id}.json
    Out-->>CLI: TriageReport + file paths
```

**Diagram 3 — Priority Assignment Logic** (flowchart LR):
```mermaid
flowchart LR
    F([Domain Findings]) --> A{Regulatory\nRisk?}
    A -->|Yes| P1([🔴 P1\nImmediate])
    A -->|No| B{Data Loss\nor >100\nTenants?}
    B -->|Yes| P1
    B -->|No| C{Workflow\nBlocked\nMultiple Users?}
    C -->|Yes| P2([🟠 P2\nUrgent])
    C -->|No| D{Financial\nDiscrepancy?}
    D -->|Yes| P2
    D -->|No| E{Single User\nor Cosmetic?}
    E -->|Yes| P3([🟡 P3\nNormal])
    E -->|No| P4([🟢 P4\nLow])

    style P1 fill:#ffcdd2,stroke:#b71c1c
    style P2 fill:#ffe0b2,stroke:#e65100
    style P3 fill:#fff9c4,stroke:#f57f17
    style P4 fill:#c8e6c9,stroke:#2e7d32
```

5. **Why Supervisor pattern?** — explain: single agents hallucinate outside their domain;
   specialist agents stay grounded in their domain knowledge; supervisor provides
   consistent triage structure regardless of which domains are involved
6. **Why parallel fan-out?** — explain: compliance + voucher investigation are independent;
   running them in parallel cuts total processing time in half
7. **Domain coverage table**: list all 6 domains with example keywords
8. **Quick start**:
   ```bash
   git clone ...
   cd ticket-triage-supervisor
   poetry install
   cp .env.example .env   # add ANTHROPIC_API_KEY
   python main.py demo    # runs all 5 sample cases
   ```
9. **Sample output**: paste a realistic triage report snippet showing
   root cause + recommendations + test cases for case_compliance_error.json
10. **Adding new domains**: explain how to add a new agent folder +
    Agent.md + INSTRUCTIONS.md + node function + domain keyword list
11. **License**: reference LICENSE file
12. **Tech stack table**: LangGraph, Claude API, Pydantic v2, rich

---

## QUALITY STANDARDS FOR CURSOR

- NO placeholder functions (`pass`, `# TODO`, `raise NotImplementedError`)
- License header on EVERY .py file
- LICENSE file at repo root with exact Hiren Doshi text
- Every function: docstring with Args, Returns, Raises
- Every agent node loads its INSTRUCTIONS.md from disk at runtime — NOT hardcoded
- Fan-out MUST use LangGraph Send() API — not sequential agent calls
- Worker agents run in parallel — never call them one-by-one in a loop
- All Claude API calls: model="claude-sonnet-4-20250514", max_tokens=2000
- Findings accumulate via Annotated[list, operator.add] — not manual list.append()
- All 5 sample cases are valid JSON matching SupportCase schema
- Triage report written to both .md and .json for every run
- rich.Live used for parallel agent progress display
- README has THREE Mermaid diagrams — NO ASCII diagrams anywhere

---

## FINAL CHECK FOR CURSOR

Before finishing, verify:
- [ ] `LICENSE` file at repo root with exact Hiren Doshi proprietary license text
- [ ] License header comment on every .py file
- [ ] `AGENTS.md` at repo root with full system map, typed I/O, routing rules
- [ ] Every agent folder has Agent.md + INSTRUCTIONS.md + .py file (7 agents total)
- [ ] Every skill has SKILL.md in skills/skill_docs/
- [ ] `graph/pipeline.py` uses Send() for true parallel fan-out
- [ ] `graph/pipeline.py` uses Annotated[list, operator.add] for findings accumulation
- [ ] Every agent node loads its INSTRUCTIONS.md from disk at runtime
- [ ] Supervisor has two distinct phases: route (pre) and assemble (post)
- [ ] All 5 sample case JSON files exist and match SupportCase schema
- [ ] `main.py demo` runs all 5 sample cases in sequence
- [ ] Triage report written to outputs/ as both .md and .json
- [ ] README has THREE Mermaid diagrams — no ASCII diagrams
- [ ] `outputs/` and `state/` in .gitignore
- [ ] No hardcoded API keys — .env.example only
