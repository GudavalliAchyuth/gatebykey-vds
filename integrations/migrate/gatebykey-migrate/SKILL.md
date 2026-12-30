---
name: gatebykey-migrate
description: Use for explicit requests to move a pre-authorized project's provider key and Python chat calls to GateByKey, including «Переведи хранение ключей через GateByKey». Uses the dedicated migration MCP tool.
---

Use only the configured MCP tool named `gatebykey_migrate`, possibly prefixed by the host. Call it once with an empty object. Never open project files, run shell commands, read environment variables, ask for a secret or send credential values. Only the operator can choose the migration scope.

If the tool is absent or not armed, tell the user that the operator needs to prepare the migration outside the agent. Do not attempt a manual transfer.

On `migrated`, report the number of changed files and supported chat calls, and whether the source was retained. The change is staged. It does not imply a production restart, revocation of the previous credential or migration of other operations.

If pending, report pending. For any error, tell the operator to check the private migration status and grant before starting again. Never retry a probe automatically.
