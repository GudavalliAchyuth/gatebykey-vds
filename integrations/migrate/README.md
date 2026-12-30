# Move a Python chat component to GateByKey

For code integration from a clean checkout without credentials or a preconfigured MCP server, start with [CLAUDE.md](../../CLAUDE.md). The procedure below is the alternative for an owner-approved key transfer on an original, unmodified staging copy.

> **Preview for a stopped staging copy.** After one-time setup, ask Claude Code, Codex or OpenClaw to **“Move this project's API key storage to GateByKey.”** The same tool works with **«Переведи хранение ключей через GateByKey»**. You may still see a client permission prompt.

The agent calls `gatebykey_migrate({})`. An owner process applies a pre-approved change to one deployment. It discovers supported calls, seals the credential to your own VDS, verifies a signed import receipt and makes one short, potentially billable test call through GateByKey. It then rewrites the selected modules and removes the local credential last. A typical result is `{"state":"migrated","files":2,"calls":3,"source_retained":false}`. The counts refer to files and call sites, not live requests.

```text
Agent + MCP  ── fixed start ──►  Owner process  ── sealed import ──►  Customer VDS
             ◄─ status only ──                 ◄─ signed receipt ──

After staging
Application  ── sealed chat ──►  GateByKey relay  ◄── outbound poll ──  VDS ──► provider
```

Migration and [agent chat](../mcp/README.md) are separate tools. The migration server takes no paths, URLs, credentials, commands, messages or model names. A host with unrestricted shell or file access could bypass this design. **Use a separate, unprivileged agent environment.** Instructions in a skill do not enforce permissions.

## Scope

- One pre-paired self-hosted node, one **new** chat grant, one operator-approved HTTPS origin and one key per run. Use a provider test account first. Managed nodes and payment operations are excluded.
- Python 3.12, UTF-8 modules with a single named `from openai import OpenAI` or `AsyncOpenAI` client per module. Key references can use `settings`, `config`, `os.environ` or `os.getenv`. A configured base URL is replaced by the VDS policy. Check the original provider and model yourself.
- `client.chat.completions.create(model=..., messages=..., max_tokens=...)` with text messages. Omitted `max_tokens` uses the binding's cap. The adapter returns `choices[0].message.content` and available usage fields. Dynamic model and token values are checked at runtime. There is no direct-provider fallback.
- No generic SDK compatibility. Streaming, tools, images, arbitrary keyword arguments, raw HTTP, custom response types and other providers' SDKs need separate work. Discovery is static. It cannot prove there are no other consumers, indirect imports, cached secrets, required settings or copies in history. Make sure the app can start without the old field.

## 1. Prepare the owner and node once

Use your own independently administered VDS. Follow [installation and pairing](../../INSTALL.md) and the [application setup](../mcp/README.md) to create the app signing key and a new IP-restricted chat grant. Download and verify the application SDK. Keep a reviewed, pinned copy outside the agent workspace. **Skip the manual provider import for this grant.** The receiver below performs it. Configure the binding with the VDS public key obtained directly from its console. Verify the app public key independently on the VDS.

```sh
# Application account, trusted POSIX host. Use paths to reviewed copies.
umask 077
MIG=/opt/gatebykey-vds/integrations/migrate
PY=/opt/gbk-app-venv/bin/python
SDK=/opt/gbk-sdk
APP=/srv/private/app-binding
ROOT=/srv/staging/chat-component
SLOT=/srv/controls/run-01
EXCHANGE=/srv/transfer/run-01

# Run once for a fresh binding. Enter only the GateByKey project token at the hidden prompt.
"$PY" -IB "$MIG/../mcp/server.py" --home "$APP" --sdk "$SDK" \
  --configure --node VERIFIED_NODE_PUBLIC_HEX --model ALLOWED_MODEL_ID --max-tokens 512

# No secret input, no edits, no network. Run again before each new migration.
"$PY" -IB "$MIG/worker.py" --root "$ROOT" --discover --key-name OPENAI_API_KEY
```

The owner and app environments need the dashboard SDK dependencies. Keep both integration directories together. Deploy the reviewed `integrations/migrate` directory on the application import path. Configure the service environment **before** switching. Use the actual absolute values for `GBK_APP_HOME` and `GBK_SDK_DIR`. The process must be able to read its own signing key and project binding.

```sh
export GBK_APP_HOME="$APP" GBK_SDK_DIR="$SDK"
export PYTHONPATH="$MIG"
```

Keep unrelated files and virtual environments outside the selected root. Discovery examines Python modules, skipping `__pycache__`. It stops on unsupported OpenAI imports or other detected uses of the same key field. Limits are 4,096 entries, 16 MB of Python, 1 MB per module and 64 changed files. To limit the scope, replace `--discover` in both commands with repeated `--file relative/path.py` arguments. If another component still needs this key, isolate it first or use `--keep-source`.

## 2. Separate the two channels

Create fresh absolute directories per run. Keep the staging root, SDK, private binding, secret file, control directory and exchange separate. No symlinks. The agent must have **no access** to application files, credentials, environment variables, backups, privileged tools, administrator sessions, the VDS or the exchange.

| Channel | Data | Minimum access |
| --- | --- | --- |
| `--slot` | `start` with the exact bytes `migrate-v1`, sanitized `status.json` in return | Agent can signal once and read progress. Owner controls the directory and status. |
| `--exchange` | `envelope.json` to the VDS and `receipt.json` back | Private to owner and VDS. No agent or relay access. |

Use an owner-controlled local filesystem that supports hard links, atomic rename and fsync. For two Unix users, a fresh owner-owned sticky setgid directory with a dedicated group (mode 3770) can serve as the control slot. Use a different private group for the exchange. For separate machines, arrange authenticated customer-run synchronization of just the named files before arming. Deliver complete files atomically, without temporary files, in the indicated directions. A private outbound sync on the VDS keeps inbound ports closed. No remote storage account or sync service is created by these scripts. Never sync the application directory, the node home or any key files.

The agent can request the authorized operation at any time while the slot is armed. Treat its status display as informational. Check the owner process result and VDS records independently.

## 3. Connect the agent

Give the agent host only the reviewed `agent.py`, `channel.py` and [MCP requirements](../mcp/requirements.txt). Install the requirements in its own virtual environment. Generate a config fragment from the agent's copy with its absolute control path. Choose one line.

```sh
python -IB agent.py --slot /srv/controls/run-01 --client claude
python -IB agent.py --slot /srv/controls/run-01 --client codex
python -IB agent.py --slot /srv/controls/run-01 --client openclaw
```

| Client | Where to use the fragment |
| --- | --- |
| [Claude Code](https://code.claude.com/docs/en/mcp) | Save the JSON privately and start `claude --strict-mcp-config --mcp-config /absolute/path/migration.json`. |
| [Codex](https://developers.openai.com/codex/mcp/) | Merge the generated table into the isolated profile's `config.toml`. Check with `codex mcp list`. |
| [OpenClaw](https://docs.openclaw.ai/tools/mcp) | Merge the `mcp.servers.gbk_migration` entry in the isolated profile. Check with `openclaw mcp probe gbk_migration`. |

Use a fresh session with only the migration tool authorized. Keep normal client approval controls. The optional [skill](gatebykey-migrate/SKILL.md) helps compatible agents select the right tool. A tool call requires exactly `{}`.

## 4. Authorize one migration

On the VDS prepare a [local chat policy](../../gate_connector/chat.example.json) without a signer field. Pin the intended origin, model and limits. Use a fresh grant UUID and the verified public signing key from the app. Place the reviewed receiver and `channel.py` outside the writable node state. Run the receiver as the node account.

```sh
# VDS console. Paths on this host may differ.
runuser -u gatebykey -- /usr/bin/python3 -IB /opt/gbk-migration/receive.py \
  --node-code /opt/gatebykey --home /var/lib/gatebykey \
  --policy /etc/gatebykey/new-chat.json --origin https://api.openai.com \
  --account GRANT_UUID --signer VERIFIED_APP_PUBLIC_HEX \
  --exchange /srv/transfer/run-01
```

Use a polling node ready for this grant. If it is the first grant, arrange for the approved connector service to be started after import so it can process the probe. Do not start a second poller. Keep clocks synchronized.

On the owner host use a private file owned by the application account, mode 0600, outside the staging tree and both channels. A dedicated one-line key file is preferred. For simple dotenv files, pass `--dotenv` and provide the exact field name. No expansion, multiline secrets or trailing comments are supported. The secret never belongs in the command line.

```sh
"$PY" -IB "$MIG/worker.py" --root "$ROOT" --discover --key-name OPENAI_API_KEY \
  --home "$APP" --sdk "$SDK" --source /srv/private/chat.env --dotenv \
  --origin https://api.openai.com --slot "$SLOT" --exchange "$EXCHANGE" \
  --arm --allow-probe
```

Arming authorizes one transfer and **one potentially billed chat call** with the fixed text `Reply with OK.` and at most 16 output tokens. The default trigger window is 600 seconds. The owner waits 120 seconds for the receipt. A completed, authenticated chat response is sufficient. There is no automatic probe retry.

Now ask your agent **«Переведи хранение ключей через GateByKey»**. If the tool is hard to discover, ask it to call `gatebykey_migrate` once with no arguments. The tool can report `pending` before the worker finishes. Check the same slot again for the final status.

## 5. Verify before cutover

- **migrated** — the selected files changed in staging. If `source_retained` is false, the field was removed or the one-line file emptied. Inspect the diff, run your own startup and application tests with the old environment variable unset, verify the grant digest as described in [installation](../../INSTALL.md), then deploy separately.
- **not_armed**, **expired** or **review_required** — check the owner and the approved inputs. The operator may need a fresh slot. Do not send the source to the agent.
- **check_grant** or **check_probe** — a grant may already be installed or a call billed. Inspect the local grant, journal and provider activity before retrying. Revoke unused grants.
- **check_deployment** or an interrupted process — inspect all selected files and the secret source before restart. Writes are atomic per file. Ordinary write errors trigger rollback of earlier edits. A machine crash or failed rollback can leave a partial change. Restore a known-good private staging copy if necessary.

This tool does not restart production, revoke an existing provider credential, erase backups or change other consumers. Rotate any previously exposed credential through the provider. The project token authenticates normal relay calls. The provider key stays in the owner process and on the customer VDS until the VDS uses it with the provider. Trust the OS, host administrators, SDK, node code and provider accordingly. A compromised administrator or existing agent access to the original secret is outside this boundary.

## Offline regression tests

From the repository root on Linux with the node and MCP requirements installed, run `python -B -m unittest discover -s integrations/migrate -v`. The suite generates ephemeral keys and exercises the real signed file exchange and node import with a simulated probe. No dashboard account, provider key or network is required.
