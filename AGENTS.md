# AGENTS.md — Support Ticket Triage Supervisor System

## System Overview
Multi-agent triage system for affordable housing software support cases.
A supervisor agent classifies incoming cases, routes to domain specialist
agents in parallel, and assembles structured triage reports.

## Architecture Diagram

```mermaid
flowchart TD
    A([Incoming Support Case\nJSON payload]) --> B[Supervisor Agent\nPRE-ROUTING]
    B --> C{Domain\nClassification}
    C -->|compliance keywords| D[Compliance Agent]
    C -->|voucher keywords| E[Voucher Agent]
    C -->|certification keywords| F[Certification Agent]
    C -->|billing keywords| G[Billing Agent]
    C -->|data keywords| H[Data Agent]
    C -->|config keywords| I[Config Agent]
    C -->|low confidence| J[All Agents\nfallback routing]
    D & E & F & G & H & I & J --> K[Supervisor Agent\nPOST-ASSEMBLY]
    K --> L[TriageReport]
    L --> M([Markdown + JSON Output])
```

## Agents

| Agent | Role | Inputs | Outputs | Hands Off To |
|---|---|---|---|---|
| Supervisor | Classify, route, assemble, prioritize | Raw SupportCase | Routed payloads + TriageReport | Worker agents |
| ComplianceAgent | Income/AMI/rent calc errors | CasePayload | ComplianceFinding | Supervisor |
| VoucherAgent | HAP/voucher processing failures | CasePayload | VoucherFinding | Supervisor |
| CertificationAgent | TIC/recertification workflow issues | CasePayload | CertificationFinding | Supervisor |
| BillingAgent | Payment/billing discrepancies | CasePayload | BillingFinding | Supervisor |
| DataAgent | Migration/import/bulk data issues | CasePayload | DataFinding | Supervisor |
| ConfigAgent | Setup/configuration problems | CasePayload | ConfigFinding | Supervisor |

## Routing Rules
- Supervisor routes to ALL agents whose domain matches case keywords
- Independent domain agents run in PARALLEL via LangGraph Send()
- If supervisor confidence in classification < 0.70: route to ALL agents
- Maximum parallel agents per case: 3 (prevents token overuse)
- If 0 agents match: route to ConfigAgent as default fallback

## Typed Inputs/Outputs
All agent boundaries use Pydantic models defined in `schemas/models.py`.

| Boundary | Type |
|---|---|
| Supervisor → Worker | `CasePayload` |
| Worker → Supervisor | `DomainFinding` (subclassed per domain) |
| Supervisor → Output | `TriageReport` |

## Handoff Targets (explicit)
- **SupervisorAgent** hands off to: ComplianceAgent, VoucherAgent, CertificationAgent, BillingAgent, DataAgent, ConfigAgent
- **All worker agents** hand off to: SupervisorAgent (via state accumulation using `Annotated[list, operator.add]`)

## State Accumulation
Worker findings accumulate in `TriageState["findings"]` using LangGraph's
`Annotated[list, operator.add]` reducer. No manual `list.append()` is used
anywhere in the codebase. Each worker node returns `{"findings": [finding]}`
and LangGraph merges them automatically across all parallel branches.

## Confidence Thresholds
| Threshold | Value | Effect |
|---|---|---|
| `KEYWORD_CONFIDENCE_THRESHOLD` | 0.70 | Below this: trigger Stage 2 Claude classification |
| `FINDING_CONFIDENCE_FLOOR` | 0.50 | Below this: discard finding entirely |
| `ESCALATION_CONFIDENCE_THRESHOLD` | 0.65 | Below this: add EscalationFlag |

## Priority Assignment Matrix
| Condition | Priority |
|---|---|
| Regulatory/compliance risk OR data loss OR >100 tenants | P1 |
| Workflow blocked for multiple users OR financial discrepancy | P2 |
| Single user workflow issue OR cosmetic/reporting bug | P3 |
| Enhancement request OR low-impact configuration issue | P4 |

## Effort Estimates
| Label | Hours |
|---|---|
| XS | < 2 hours |
| S | 2–4 hours |
| M | 4–8 hours |
| L | 1–3 days |
| XL | > 3 days |

## File Structure
```
agents/
├── supervisor/      supervisor_route_node + supervisor_assemble_node
├── compliance/      compliance_agent_node
├── voucher/         voucher_agent_node
├── certification/   certification_agent_node
├── billing/         billing_agent_node
├── data/            data_agent_node
└── config/          config_agent_node

skills/
├── attachment_reader.py    — extract content from case attachments
├── case_classifier.py      — two-stage domain classification
└── skill_docs/             — SKILL.md documentation per skill

graph/
└── pipeline.py             — StateGraph with Send() fan-out

schemas/
└── models.py               — all Pydantic models + TriageState TypedDict

config/
└── settings.py             — domain keywords, thresholds, model config
```

## Adding a New Domain Agent
1. Create `agents/{domain}/` with `Agent.md`, `INSTRUCTIONS.md`, `{domain}_agent.py`
2. Add the domain to `DOMAIN_KEYWORDS` in `config/settings.py`
3. Add the node name to `_DOMAIN_TO_NODE` in `graph/pipeline.py`
4. Register the node with `graph.add_node(...)` and `graph.add_edge(...)` in `build_graph()`
5. Add the finding class to `schemas/models.py` and `_DOMAIN_FINDING_CLASSES` in supervisor
