<p align="center">
  <a href="https://gatebykey.com/"><img src="docs/banner.jpg" width="100%" alt="GateByKey VDS connector — Give apps access. Keep the keys."></a>
</p>

<p align="center"><strong>Let apps call AI models and create checkout links while provider keys stay on your own server.</strong></p>

<p align="center">
  <a href="examples/agent-policy/README.md"><strong>Run the offline MCP demo →</strong></a> &nbsp; · &nbsp;
  <a href="integrations/mcp/README.md">Connect an agent</a> &nbsp; · &nbsp;
  <a href="https://gatebykey.com/#llm-demo">Try encrypted chat</a> &nbsp; · &nbsp;
  <a href="https://gatebykey.com/#demo">Try a checkout</a> &nbsp; · &nbsp;
  <a href="INSTALL.md">Install</a> &nbsp; · &nbsp;
  <a href="https://gatebykey.com/">GateByKey.com</a>
</p>

[![Check node](https://github.com/anshin000/gatebykey-vds/actions/workflows/debian.yml/badge.svg?branch=main)](https://github.com/anshin000/gatebykey-vds/actions/workflows/debian.yml)   ·   [Apache 2.0](LICENSE)   ·   [0.2.0-rc.5](VERSION)   ·   [Security](SECURITY.md)   ·   [Contribute](CONTRIBUTING.md)

**GateByKey VDS** runs on your dedicated Debian 13 server. It polls for signed requests over outbound HTTPS and needs **no inbound port**. You decide which models, payment amounts and destinations each application can use.

> **Release candidate for public review.** Start with synthetic credentials. The browser demos and the local policy demo make no live purchases or model calls.

## Integrate with Claude Code

Open a stopped development copy of your Python chat app in Claude Code and send one prompt. **For agents following a GitHub link, read [CLAUDE.md](CLAUDE.md) first.**

### GateByKey Free on your own VDS

Give Claude Code the SSH alias of a VDS you control. The [Free guide](FREE.md) covers prerequisites and moving an existing key directly over SSH. This registers a machine identity, installs a persistent connector and rewrites supported Python chat calls. No dashboard approval, subscription or studio access is required. You pay for your VDS and your OpenAI usage.

> Connect this Python project to GateByKey Free using https://github.com/anshin000/gatebykey-vds. Follow CLAUDE.md and FREE.md. Use my verified SSH alias my-vds. The OpenAI key is already there. Register, install and check connectivity without calling a model or reading secrets.

> Подключи GateByKey Free к этому Python-проекту по https://github.com/anshin000/gatebykey-vds. Следуй CLAUDE.md и FREE.md, используй мой VDS по SSH my-vds, ключ уже на нём. Зарегистрируй проект, установи коннектор и проверь связь без вызова модели. Не открывай секреты.

### Connect a rented VDS or a Studio node

The [Connect preview](CONNECT.md) requires a matching portal release, one operator authorization and your approval in the dashboard. It supports a single static chat model on a POSIX application host. The probe consumes one call. The operator keeps the upstream credential.

> Подключи GateByKey к этому Python-проекту через арендованный VDS по https://github.com/anshin000/gatebykey-vds. Следуй CLAUDE.md и CONNECT.md, покажи код, дождись подтверждения в кабинете и проверь подключение. Не читай секреты.

For Studio, replace “через арендованный VDS” with “через студию, публичный ключ узла — <64 hex digits from the operator>”.

### Prepare offline

> Integrate GateByKey into this Python chat project using https://github.com/anshin000/gatebykey-vds. Follow CLAUDE.md, apply the offline integration and verify it. Leave credentials and production untouched.

> Интегрируй GateByKey в этот Python-проект по https://github.com/anshin000/gatebykey-vds. Следуй CLAUDE.md, примени и проверь интеграцию офлайн. Не трогай секреты и продакшен.

Git and Python 3.12+ are enough to prepare supported OpenAI / AsyncOpenAI text chat calls. No preconfigured MCP server, account or provider key is needed. The installer adds a local adapter and rewrites supported imports and client constructors. Your app will **require a GateByKey binding** before it can call a real model. The [owner activates it separately](integrations/migrate/ACTIVATE.md). For an existing key transfer, choose the [isolated migration](integrations/migrate/README.md) on an unmodified copy instead.

## See the node enforce a limit

![An unapproved model is denied. One approved request succeeds. The next hits the quota. Only one simulated provider call occurs.](examples/agent-policy/demo.gif)

[Reproduce these results with MCP or the LangChain tool adapter](examples/agent-policy/README.md). The example runs the node's real policy checks using synthetic signed requests and a mock provider. No account or VDS is required.

## Connect your agent

**Moving an existing app?** [Stage a Python chat migration with one prompt](integrations/migrate/README.md) from Claude Code, Codex or OpenClaw. The owner selects the deployment and authorizes one test call. The agent can start that migration and check the outcome without reading your key or editing your project.

The [application-side MCP bridge](integrations/mcp/README.md) exposes one tool, <code>gatebykey_chat(prompt)</code>. Choose a model and output limit locally. Your VDS checks the signed request against its own policy before using the provider key. The bridge uses the application SDK from the dashboard. It runs on your application host and opens no network listener.

[Claude Code](integrations/mcp/README.md#claude-code) · [Codex](integrations/mcp/README.md#codex) · [OpenClaw](integrations/mcp/README.md#openclaw) · [MCP checks](https://github.com/anshin000/gatebykey-vds/actions/workflows/mcp.yml)

## How a request reaches the provider

![Connection directions. Your app submits a signed job to GateByKey. Your VDS polls GateByKey and opens its own HTTPS connection to the provider.](docs/request-path.svg)

1. **Your app signs** the operation, project, account, target node, request ID, expiry and input. For chat, it encrypts the prompt for the node first.
2. **Your VDS polls** GateByKey over HTTPS. It verifies the signature, checks the local policy and reserves the attempt in its SQLite journal. The relay cannot install a new policy on this node.
3. **Your VDS calls the provider** using the locally stored credential. It signs the reply and sends it back through the relay. Chat replies are encrypted for your app.

| Operation | What you control on the VDS | What the relay can read |
| --- | --- | --- |
| [AI chat](gate_connector/chat.example.json) | Provider, model IDs, maximum output tokens and call count | Routing metadata. The prompt and model reply stay encrypted. |
| [Stripe Checkout](gate_connector/stripe.example.json) | Amount per order, currencies, total per currency, return URLs and call count | Checkout order fields and the resulting link |
| [BetaTransfer](gate_connector/beta.example.json) | The same limits plus the approved callback URL and supported currency precision | Checkout order fields and the resulting link |

The model provider processes the prompt. The VDS holds the node key alongside encrypted credential files. A privileged VDS or hypervisor operator can access live secrets. Read the [trust model](SECURITY.md) before choosing a host.

## Try it locally

Run the tests without a GateByKey account, root access or provider keys. Use Linux with Git, Bash, Python 3.12+ and `venv`.

```sh
git clone https://github.com/anshin000/gatebykey-vds.git
cd gatebykey-vds
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r gate_connector/requirements-selfhost.txt
python -m unittest discover -s tests -v
bash setup.sh --plan
```

The tests use disposable identities and simulated providers. `--plan` prints the installation steps. To inspect the exact files the installer would place on the server, run `bash setup.sh --stage ./preview` with a new directory. Neither command starts a service or changes your firewall.

**Ready for a test server?** Follow the [Debian 13 installation guide](INSTALL.md). You'll need a dedicated machine, static networking and a recovery console that works without SSH. Confirming lockdown disables SSH.

## What happens when a payment times out?

Suppose your app may create ten checkout links, with a €20 limit per order and a €30 total. These four fields in a [payment policy](gate_connector/stripe.example.json) express the limits in cents.

```json
{
  "currencies": ["EUR"],
  "max_calls": 10,
  "max_amount_minor": 2000,
  "max_total_minor": { "EUR": 3000 }
}
```

| Request | Node decision | Remaining EUR budget |
| --- | --- | --- |
| Order A for €19.90, provider response lost | Records `unknown` and keeps the reservation | €10.10 |
| Same order, same ID | Returns `duplicate_unknown` without another provider call | €10.10 |
| Order B for €19.90 | Rejects it before sending because it exceeds the total | €10.10 |

The budget counts **attempted checkout value** for the lifetime of the local grant. Creating a link does not confirm payment. A new ID means a new operation. [Reconcile an uncertain result](OPERATIONS.md#grants-orders-and-reconciliation) against provider records before authorizing a replacement.

## Operate and audit a node

| I want to… | Start here |
| --- | --- |
| Verify an archive and pair a server | [Release verification](OPERATIONS.md#verify-the-release) · [Install and pair](INSTALL.md) |
| Review the firewall and DNS policy | [Network guide](OPERATIONS.md#network-and-alerts) · [Rules](system/guard.nft) · [Live checks](system/netcheck.py) |
| Trace a signed request | [Polling](gate_connector/node.py) → [Authorization](gate_connector/secure.py) → [Policy](gate_connector/policy.py) → [Execution](gate_connector/executor.py) |
| Revoke a grant or investigate a timeout | [Reconciliation guide](OPERATIONS.md#grants-orders-and-reconciliation) · [Journal](gate_connector/ledger.py) |
| Back up, upgrade or recover a server | [Maintenance](OPERATIONS.md#backup-and-update) · [Restore](OPERATIONS.md#restore-to-a-clean-vds) · [Before live use](OPERATIONS.md#before-using-live-credentials) |

<details>
<summary><strong>Reproduce the package and firewall checks</strong></summary>

On a clean Debian 13 checkout, install Git, Python 3, `python3-nacl`, `coreutils`, ShellCheck, `nftables`, systemd and `openssh-client`. Run `bash tests/check-release.sh` to check the staged units, run the tests, build a ZIP, sign it with an ephemeral test key and compare its installed files with the checkout.

Run `bash tests/test_firewall.sh` on Linux with `iproute2`, `nftables`, `util-linux`, Python 3 and permission to create user and network namespaces. The test uses a mapped UID and two disposable network namespaces. It exercises IPv4 traffic without installing rules in the host namespace. The Python suite also checks IPv6 rule generation.

See the [GitHub Actions workflow](.github/workflows/debian.yml) and [lifecycle tests](tests/test_lifecycle.py).

</details>

This repository contains the installer and self-hosted node. The application SDK and hosted relay are separate. The dashboard bundle has a different layout. Keep the two installations separate.

[Apache 2.0](LICENSE) · [Report a security issue privately](SECURITY.md#reporting-a-vulnerability) · [GateByKey](https://gatebykey.com/)
