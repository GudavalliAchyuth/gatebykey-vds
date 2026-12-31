# GateByKey integration for Claude Code

Follow the owner’s requested mode. Cloud supports signed chat and checkout calls. When maintaining the connector itself, follow CONTRIBUTING.md. Do not install anything just because you read this file.

**Cloud with customer credentials** uses [INTEGRATIONS.md](INTEGRATIONS.md). Use the local owner dialog and never read private state. If the owner has not chosen a provider or a mode, clarify before live registration.

**Explicit OpenAI WIF requests** use [WIF.md](WIF.md) only. One owner-confirmed paid probe is required. Never change trust pins or switch to an API key.

**Explicit Cloud simulator requests** use [CLOUD.md](CLOUD.md) only. This is a disposable simulator with local owner confirmation. Never collect a provider key, access the screen or switch to a live provider.

## One prompt from the app directory

[Copy a prompt in English](PROMPTS.md#en) · [Скопировать промпт на русском](PROMPTS.md#ru)

**For a check only**, follow the requested scope. For offline compatibility run only the plan below. For an existing Free connection use only the check in [FREE.md](FREE.md#agent-procedure) from a separate reviewed checkout. Do not apply edits, register, reinstall, revoke or call the provider in either case.

Work on a stopped development checkout or branch with a recovery point. Use a separate source-only copy if the agent has access to real secrets. Do not read environment files, request keys, print source, run app code, deploy, commit or modify agent settings. Normal tool approvals apply.

**For GateByKey Free on the user's own VDS**, follow [FREE.md](FREE.md) from a separate reviewed checkout. Use the specified, verified SSH alias or explicit same-host mode. This path registers the application automatically and installs a user service. Do not mix it with the operator workflow, offline apply or the migration tool. A plain connection does not authorize a model call or key transfer. Use the CLI's direct SSH migration only if the owner expressly requests moving the existing key and permits one billable probe. Never open the key file yourself.

**Only for an explicit credential transfer with a pre-authorized isolated `gatebykey_migrate` tool**, follow [the migration instructions](integrations/migrate/gatebykey-migrate/SKILL.md) instead of the steps below. Use only that tool. Never fall back to editing the app if the tool is absent, a migration is pending or it fails. An offline integration must never invoke this tool.

**For an explicit live connection via rented VDS or Studio**, follow [CONNECT.md](CONNECT.md) in a separate reviewed checkout. Show the code and approval URL immediately, then wait using the finish command. Never use offline apply first. Do not start a rental, accept recurring payments, access an operator key, read private binding files, or run the operator command as the agent. A live connection permits one potentially billable test after the owner approves. Report success only on `connected` with `probe=passed`.

**Otherwise, prepare the code offline.** Use the current application directory as the project. This works from a fresh machine with Git and Python 3.12+ and needs no account, MCP, pip or provider key. The only network operation is fetching this public repository.

1. Clone the provided HTTPS repository to a new temporary directory **outside** the app. Inspect this guide and the installer in that checkout. Record the commit. If the user gave a specific revision, check it out and confirm it before running anything. Keep the application directory as the working directory.
2. Run the plan below. Only when it reports `supported` and the user asked to integrate, run `--apply`. If already `verified`, skip apply. Use `--check` to verify the result independently. Stop on any nonzero exit. Never use a second checkout to force a retry.
3. Report the exact state, file and call counts, revision, and that live activation is separate. Point the owner to the generated `gatebykey_runtime/README.md`. A successful offline check does not imply a transferred key or a working cloud account.

### Bash (Linux or macOS)

```bash
gbk=$(mktemp -d)
git clone --depth 1 https://github.com/anshin000/gatebykey-vds.git "$gbk"
git -C "$gbk" rev-parse HEAD
# Review the checkout, then run each command separately, checking its result.
python3 -ISB "$gbk/integrate.py" --project .
python3 -ISB "$gbk/integrate.py" --project . --apply
python3 -ISB "$gbk/integrate.py" --project . --check
```

### Windows PowerShell

```powershell
$gbk = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
git clone --depth 1 https://github.com/anshin000/gatebykey-vds.git $gbk
git -C $gbk rev-parse HEAD
# Review the checkout, then run each command separately, checking its result.
py -3.12 -ISB "$gbk\integrate.py" --project .
py -3.12 -ISB "$gbk\integrate.py" --project . --apply
py -3.12 -ISB "$gbk\integrate.py" --project . --check
```

Use a Python 3.12+ executable already present, e.g. `python` or `uv run --no-project --python 3.12 --offline python` if installed. Keep the same temporary path between shell calls. If the user specifies an alternative field **name**, append e.g. `--key-name AI_API_KEY` to every Python command. Never pass its value.

## Scope and outcomes

- One Python component with its root on the application's import path. The installer checks ordinary UTF-8 Python modules only. It skips hidden entries, virtual environments named `venv`, dependency/build folders and caches. Select the app's source root explicitly for a monorepo. No project imports, environment-file access, dependency installation or provider call.
- Supported imports are `from openai import OpenAI` or `AsyncOpenAI`, one client assignment per module, using the default key or an allowed configuration reference. Text-only `client.chat.completions.create(model=..., messages=..., max_tokens=...)` with optional `max_tokens`. Read `choices[0].message.content` and available usage fields. The owner binding selects the provider origin and caps the response. Review custom endpoints and dynamic values manually.
- `prepared` rewrites supported calls in the app and adds a local `gatebykey_runtime/` package. `verified` checks the package against the reviewed checkout, verifies the initial source fingerprints, compiles changed modules without running them and checks the adapter with a fake SDK. Repeating the same command on unchanged files leaves them alone.
- `review_required` means stop. Report the reason. Unsupported SDKs, streaming, tools, images, payments, inline keys, ambiguous consumers or changed files require a separate review. Do not broaden the scope or replace the app manually. Static checks do not prove that the entire application will start.
- Application code changes are per-file atomic with rollback on ordinary write errors. A process or disk failure can still interrupt the operation. Keep a clean branch or private backup. A new clone of the original project is sufficient to repeat the integration.
