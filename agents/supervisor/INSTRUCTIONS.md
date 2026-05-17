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
fix_recommendations: numbered list, each with title + steps + owner_hint + priority.
test_guidance: each test case has title + precondition + steps + expected_result.
impact_analysis: include affected_modules, estimated_tenants_affected,
  regulatory_risk (bool), regulatory_risk_description, financial_impact (bool),
  financial_impact_description.
