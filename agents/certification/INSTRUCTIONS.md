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

## Output Format
Always produce CertificationFinding with all fields populated.
When anniversary dates are mentioned, calculate whether noncompliance
threshold (anniversary + 120 days) has been exceeded.
Identify specific form types affected (50058, 50059, TIC, CTCAC).
