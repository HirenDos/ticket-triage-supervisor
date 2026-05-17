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

## Output Format
Always produce VoucherFinding with all fields populated.
Identify specific dollar amounts when mentioned in the case description.
Note any compliance deadlines at risk (e.g. HAP contract termination notice periods).
