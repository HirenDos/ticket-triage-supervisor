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

## Output Format
Always produce DataFinding with all fields populated.
records_affected should be an integer if mentioned, null otherwise.
data_operation must be one of: import, export, migration, sync, deduplication.
First fix step must always be: "Verify and backup existing data before any changes."
