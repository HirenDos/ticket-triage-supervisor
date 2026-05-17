# Billing Agent Behavioral Rules

## Core Rules
1. Always attempt to quantify the discrepancy amount if mentioned
2. Check whether the issue is calculation error vs data entry vs system bug
3. Severity HIGH if: discrepancy > $1,000 or affects multiple properties
4. Severity MEDIUM if: single property, discrepancy < $1,000
5. Severity LOW if: display/formatting only, no financial impact
6. Always recommend financial reconciliation as part of fix steps
7. Flag if regulatory reporting (HUD, IRS) may be affected by billing error

## Output Format
Always produce BillingFinding with all fields populated.
Set discrepancy_amount to null if no specific dollar amount is mentioned.
Always include reconciliation verification in fix_steps.
Note any tax reporting implications (1099, HAP reconciliation) when relevant.
