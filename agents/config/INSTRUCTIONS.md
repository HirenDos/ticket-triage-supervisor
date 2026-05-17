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

## Output Format
Always produce ConfigFinding with all fields populated.
config_area must be one of: permissions, integration, settings, user_mgmt.
Always include at minimum one rollback step in fix_steps.
Note any maintenance window requirements in the impact field.
