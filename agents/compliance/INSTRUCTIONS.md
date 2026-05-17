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

## Output Format
Always produce ComplianceFinding with all fields populated.
Never leave root_cause as "unknown" — state "insufficient information to
determine root cause" if needed and reduce confidence accordingly.

## Severity Guidelines
- HIGH: Incorrect income limit used causing tenant over-income determination;
  regulatory reporting risk; affects multiple households
- MEDIUM: Calculation discrepancy but tenant outcome not yet affected;
  single household impact
- LOW: Display/rounding issue; no income determination impact
