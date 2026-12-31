# Contributing to GateByKey VDS

The public project covers the dedicated VDS installer, connector and their tests. You can contribute without a GateByKey account, hosted gateway or provider key.

## Community Q&A

[Ask a general question](https://github.com/anshin000/gatebykey-vds/issues/new?template=question.yml) or [reply to another contributor](https://github.com/anshin000/gatebykey-vds/issues?q=is%3Aissue%20is%3Aopen%20label%3Aquestion). For a correction or new answer, edit [English](FAQ.md) or [Russian](FAQ.ru.md) and open a pull request. You can contribute in one language. Link the matching question if there is one.

For example, “Does a rejected chat request use my last call?” Give the short answer first, specify which check failed, point to [the quota tests](tests/test_controls.py) and distinguish a denial before dispatch from an attempt with an uncertain result. For documentation changes, check the links and describe how you verified the claim. Use synthetic data only.

**Suspected vulnerability or disclosure?** [Report privately](https://github.com/anshin000/gatebykey-vds/security/advisories/new). Follow [SECURITY.md](SECURITY.md#reporting-a-vulnerability).

## Provider contributions

Propose a new API destination in **[GateByKey Providers](https://github.com/anshin000/gatebykey-providers)**. You can [suggest any model by name](https://github.com/anshin000/gatebykey-providers/issues/new?template=llm.yml), [vote on existing requests](https://github.com/anshin000/gatebykey-providers/issues?q=is%3Aissue%20is%3Aopen%20label%3Allm) or [propose a technical integration](https://github.com/anshin000/gatebykey-providers/issues/new?template=provider.yml). To contribute a chat profile, follow the [Mistral AI example PR](https://github.com/anshin000/gatebykey-providers/pull/4) and [catalog guide](https://github.com/anshin000/gatebykey-providers/blob/main/CONTRIBUTING.md). Include links to related issues when a change spans both projects.

Use this repository for the installer, connector and local policies. See [provider records](docs/providers.md#review-a-snapshot) for the offline catalog check. Changes to trusted transports, order validation, secret handling and signing need separate connector review and synthetic request captures. Include at least one denial test that proves there was no provider call.

## Pick a task

Browse [starter issues](https://github.com/anshin000/gatebykey-vds/labels/good%20first%20issue) or [requests for help](https://github.com/anshin000/gatebykey-vds/labels/help%20wanted). Small, reproducible changes are easiest to review. If you want to change the protocol, discuss compatibility in an issue before writing a large patch.

Before you start work on an issue, check the assignee and comments. If the issue is free, leave a comment saying you're taking it, then go ahead. A maintainer can assign the issue to you later. If someone is already working on it, coordinate with them in the issue or pick another task. If your plans change, leave a comment so someone else can pick it up.

## Check a change

Follow [the local setup](README.md#try-it-locally) on Linux with Python 3.12+. From the repository root, activate the virtual environment and run:

### What should I run?

Run each applicable row from the repository root. Discovery under `tests/` does not include either integration directory.

| Files changed | Offline command | What it checks |
| --- | --- | --- |
| `gate_connector/`, `system/`, `tests/` | `python3 -m unittest discover -s tests -v` | Node controls and delivery, including simulated provider calls. For installer changes also run `bash setup.sh --plan`. |
| `integrations/mcp/` | `python -B -m unittest discover -s integrations/mcp -v` | The [MCP bridge](integrations/mcp/README.md#verification) with a fake SDK boundary. |
| `integrate.py`, `integrations/migrate/` | `python -B -m unittest discover -s integrations/migrate -v` | [Offline preparation](README.md#prepare-offline) in disposable projects without a live provider. |

The [node workflow](.github/workflows/debian.yml) runs the first suite via
[check-release.sh](tests/check-release.sh). For the integration suites, follow the
[MCP workflow](.github/workflows/mcp.yml) in a separate development virtual environment.
Run both when changing the bridge bundled by the migration helper.

For the optional MCP example, use the [separate demo environment](examples/agent-policy/README.md). Leave agent dependencies out of the VDS runtime. For packaging and firewall changes, see the checks under [the workflow](.github/workflows/debian.yml). List any checks you could not run.

Use disposable data. Keep signing keys, customer details, real prompts, orders, configuration and raw logs out of commits, screenshots, issue descriptions and test fixtures. Report suspected security problems [privately](SECURITY.md#reporting-a-vulnerability).

## Open a pull request

Describe the user-visible change, link the issue when applicable and include the exact checks you ran. Update relevant docs and add a focused regression test for behavior changes. For changes to policy checks or accounting, describe the expected decision and provider call count.
