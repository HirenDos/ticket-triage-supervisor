# Support Ticket Triage Supervisor — Multi-Agent Supervisor Pattern

> **Route. Investigate. Synthesize.** Automated triage for affordable housing software support cases with domain-specialist agents.

---

## What This System Does

Affordable housing software support teams receive hundreds of cases weekly covering compliance calculations, voucher processing failures, certification workflow errors, billing discrepancies, data migrations, and configuration issues. Manual triage by a senior engineer takes hours. This system does it in seconds.

Incoming cases are classified by a supervisor agent, routed to domain-specialist worker agents running in parallel, and synthesized into a structured triage report with root cause analysis, fix recommendations, impact analysis, and test guidance.

---

## Design Pattern: Supervisor → Worker → Assembly

The **Supervisor pattern** solves a core problem with single-agent AI systems: a single agent asked to analyze compliance AND voucher AND data issues simultaneously will hallucinate outside its domain knowledge or produce shallow analysis across all areas.

This system uses **domain specialists**:
- Each specialist agent has a focused INSTRUCTIONS.md grounding it in its domain
- The supervisor never does domain-specific analysis — it only routes and assembles
- Workers run in parallel via LangGraph `Send()` — no sequential bottleneck
- The assembly phase synthesizes findings into one coherent report regardless of which domains were involved

---

## Architecture Diagrams

### Diagram 1 — System Architecture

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

### Diagram 2 — LangGraph Execution Flow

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

### Diagram 3 — Priority Assignment Logic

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

---

## Why Supervisor Pattern?

Single agents hallucinate outside their domain. When asked to analyze a case spanning compliance calculations AND voucher payment failures simultaneously, a single agent either misses nuance in one area or conflates domain-specific rules.

Specialist agents stay grounded because their INSTRUCTIONS.md constrains their perspective:
- The compliance agent knows the difference between 50%, 60%, and 80% AMI thresholds
- The voucher agent knows HAP contract termination notice periods and OARQ deadlines
- The certification agent knows when anniversary + 120 days triggers noncompliance

The supervisor provides consistent triage structure regardless of which domains are involved — it assembles, deduplicates, and prioritizes without doing domain analysis itself.

---

## Why Parallel Fan-out?

Compliance investigation and voucher investigation are **independent** — neither needs the other's results to start. Running them sequentially doubles the processing time for no benefit.

LangGraph `Send()` dispatches each agent concurrently. A case spanning 3 domains completes in roughly the time of a single agent call, not 3× that time.

---

## Domain Coverage

| Domain | Example Keywords | Specialist Focus |
|---|---|---|
| **compliance** | income limit, AMI, rent calculation, TIC, over-income, student rule | HUD/LIHTC/HOME/RD income and rent limits |
| **voucher** | HAP, HCV, voucher, OARQ, special claim, repayment agreement | HAP payment processing, PHA interfaces |
| **certification** | recertification, annual cert, 50058, 50059, move-in, interim | Tenant certification workflows and form submission |
| **billing** | invoice, charge, billing, fee, refund, discrepancy | Payment reconciliation, subscription issues |
| **data** | import, migration, NAHMA, XML, bulk, duplicate, sync | Data migrations, bulk imports, API sync |
| **config** | permissions, setup, configuration, role, access, integration | User access, system settings, integrations |

---

## Quick Start

```bash
git clone https://github.com/HirenDos/ticket-triage-supervisor
cd ticket-triage-supervisor
poetry install
cp .env.example .env   # add ANTHROPIC_API_KEY
python main.py demo    # runs all 5 sample cases
```

### Triage a single case
```bash
python main.py triage --input sample_cases/case_compliance_error.json
python main.py triage --input sample_cases/case_multi_domain.json --verbose
```

### View past reports
```bash
python main.py show-report --case-id CASE-2026-001
python main.py history
```

---

## Sample Output

Below is a representative excerpt from the triage report generated for `case_compliance_error.json` (CASE-2026-001):

```
Triage Report — CASE-2026-001
Priority: P1 — IMMEDIATE  |  Effort: M  |  Agents: compliance, certification
Processing Time: 8.4s     |  Confidence: 87%

Root Cause Analysis
───────────────────
The system is referencing a stale AMI income limit table for Sacramento County
that has not been updated to reflect the current HCD-published limits for the
2025–2026 program year. The 60% AMI limit for a 3-person household is stored
as $38,220 instead of the correct $41,580 — a $3,360 discrepancy that triggers
false over-income flags. Four units currently in annual recertification are
affected with an immediate risk of incorrect denial.

Fix Recommendations
───────────────────
1. Update AMI income limit tables for Sacramento County (Engineering — HIGH)
   • Pull current limits from HCD published tables (hcd.ca.gov)
   • Update income_limits table for county_id = SAC, program = LIHTC, year = 2026
   • Recalculate income qualification for all 4 affected units
   • Notify property manager of corrected results

2. Add automated AMI table staleness check (Engineering — MEDIUM)
   • Add validation: flag if income limit table not updated within 90 days of fiscal year
   • Add admin alert when HCD publishes new limits

Impact Analysis
───────────────
Affected Modules:  Certification, Income Qualification
Tenants Affected:  4 households (potential expansion to all LIHTC units in county)
Regulatory Risk:   YES — Incorrect over-income determination creates LIHTC
                   compliance risk and potential loss of low-income housing credits
Financial Impact:  YES — False over-income denial could trigger tenant grievance
                   and audit trigger from CTCAC
```

---

## Adding a New Domain Agent

1. Create `agents/{domain}/` with three files:
   - `Agent.md` — describe the agent's role, inputs, outputs
   - `INSTRUCTIONS.md` — behavioral rules the agent loads at runtime
   - `{domain}_agent.py` — node function that calls Claude and returns a finding

2. Add domain keywords to `DOMAIN_KEYWORDS` in `config/settings.py`

3. Add the finding class to `schemas/models.py` (subclass `DomainFinding`)

4. Register in `graph/pipeline.py`:
   ```python
   graph.add_node("{domain}_agent", {domain}_agent_node)
   graph.add_edge("{domain}_agent", "supervisor_assemble")
   _DOMAIN_TO_NODE["{domain}"] = "{domain}_agent"
   ```

5. Add to `_DOMAIN_FINDING_CLASSES` in `agents/supervisor/supervisor.py`

---

## Tech Stack

| Component | Technology |
|---|---|
| **Agent orchestration** | LangGraph `^0.2.0` — StateGraph + Send() fan-out |
| **LLM** | Anthropic Claude (`claude-sonnet-4-20250514`) |
| **Data validation** | Pydantic v2 — strict typed boundaries between agents |
| **Console output** | rich — panels, tables, Live progress display |
| **PDF extraction** | pdfplumber |
| **State persistence** | LangGraph SQLite checkpointer |
| **Configuration** | python-dotenv |

---

## License

Copyright (c) 2026 Hiren Doshi. All rights reserved.
See [LICENSE](LICENSE) for terms. Proprietary — portfolio use only.
