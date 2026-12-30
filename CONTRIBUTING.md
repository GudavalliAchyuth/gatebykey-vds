# Contributing to GateByKey VDS

The public project covers the dedicated VDS installer, connector and their tests. You can contribute without a GateByKey account, hosted gateway or provider key.

## Pick a task

Browse [starter issues](https://github.com/anshin000/gatebykey-vds/labels/good%20first%20issue) or [requests for help](https://github.com/anshin000/gatebykey-vds/labels/help%20wanted). Small, reproducible changes are easiest to review. If you want to change the protocol, discuss compatibility in an issue before writing a large patch.

Before you start an issue, leave a comment saying you'd like to work on it. If someone has already claimed it, coordinate with them in the issue or pick another task. A maintainer will confirm your claim in a reply and assign the issue to you. Wait for that confirmation before opening a PR. If your plans change, leave a comment so someone else can pick it up.

## Check a change

Follow [the local setup](README.md#try-it-locally) on Linux with Python 3.12+. From the repository root, activate the virtual environment and run:

```sh
python -m unittest discover -s tests -v
bash setup.sh --plan
```

For the optional MCP example, use the [separate demo environment](examples/agent-policy/README.md). Leave agent dependencies out of the VDS runtime. For packaging and firewall changes, see the checks under [the workflow](.github/workflows/debian.yml). List any checks you could not run.

Use disposable data. Keep signing keys, customer details, real prompts, orders, configuration and raw logs out of commits, screenshots, issue descriptions and test fixtures. Report suspected security problems [privately](SECURITY.md#reporting-a-vulnerability).

## Open a pull request

Describe the user-visible change, link the issue when applicable and include the exact checks you ran. Update relevant docs and add a focused regression test for behavior changes. For changes to policy checks or accounting, describe the expected decision and provider call count.
