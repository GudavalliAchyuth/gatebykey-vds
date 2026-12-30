# GateByKey VDS node

This repository covers the two parts that run on a customer's dedicated server.

1. [Host setup](setup.sh) installs an unprivileged service, prepares private state and provides a separate firewall activation step.
2. [The node](gate_connector/selfhost.py) stores encrypted credentials, polls GateByKey over outbound HTTPS, checks signed operations against local policy and calls a provider. The application SDK and the hosted gateway are separate.

A provider credential can be entered at a private console or supplied in a sealed file. It is not a field in a relay response. The encrypted files and the private node key live on this machine. Read [SECURITY.md](SECURITY.md) before deployment.

## Scope of this release candidate

Start on a dedicated test machine. The [operations guide](OPERATIONS.md) covers release verification, backups, updates, rollback, restore and uncertain orders. Use synthetic credentials until you verify your own deployment and provider integration. A privileged VDS or hypervisor operator is outside the isolation boundary. Rule verification is periodic. Rehearse interrupted updates and off-node restore before relying on the service. Do not mix this tree with an older dashboard archive. The directory layout and commands differ. The dashboard archive also contains client code, while this tree only targets the self-managed VDS. No hosted components or working credentials are needed to run the tests.

The service cannot install profiles sent by the relay. The operator authorizes each provider locally. The read-only service view of the credential directory is separate from the writable `runtime/journal.db`. This does not isolate a running process from secrets it must use.

## Inspect without changing the host

```sh
bash setup.sh --plan
bash setup.sh --stage ./preview
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r gate_connector/requirements-selfhost.txt
python -m unittest discover -s tests -v
python -m gate_connector.selfhost --help
```

Staging writes files to a new directory. It does not activate services or a firewall. Tests use temporary identities, synthetic credentials and an in-memory relay. Use Python 3.12 or later.

On a clean checkout on Debian 13, run `bash tests/check-release.sh` with git, Python 3, python3-nacl, coreutils, shellcheck, nftables, systemd and openssh-client installed. It runs the unit suite, checks the staged units, builds and verifies a ZIP with an ephemeral test key and compares its installed files. [CI](.github/workflows/debian.yml) also runs the firewall test separately. No production key is used.

On Linux, `bash tests/test_firewall.sh` exercises the filter in disposable network namespaces with two synthetic peers, using TCP test listeners. Run as an ordinary account with `iproute2`, `nftables`, `util-linux`, Bash and unprivileged user namespaces available. The test substitutes the mapped test UID for the service user. It never loads rules into the host namespace. The Python tests check the IPv6 rule output, while this network test exercises IPv4.

## Installation on a new test VDS

This initial installer targets a fresh Debian 13 system with systemd, static network configuration and a working provider console. It is not an upgrade path for an existing installation. Use a disposable machine first. Do not copy the files over an existing state directory. Review the systemd units and [guard.nft](system/guard.nft) before running as root.

1. Test the independent console and recovery boot path. Make sure local administrator login works without SSH. Confirm network configuration survives reboot without DHCP. Do not run on a shared host, router or container server.
2. After [verifying the release](OPERATIONS.md#verify-the-release) on the server run `bash setup.sh --install` as root. The installer uses Debian packages, creates a dedicated service account and generates a new node key. This step leaves the firewall and SSH unchanged. Verify security updates are configured for your distribution.
3. [Register a project](https://gatebykey.com/register/) and issue a one-time pairing code. On the VDS run the following commands as root, using the tenant and project UUID from the dashboard. Enter the code only at the hidden prompt. Compare the displayed public key with the one in the dashboard before accepting it.

```sh
cd /opt/gatebykey
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost join TENANT PROJECT_UUID
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost show
```

4. Adapt [chat](gate_connector/chat.example.json), [Stripe](gate_connector/stripe.example.json) or [BetaTransfer](gate_connector/beta.example.json). Replace all example domains. Verify the callback independently even when hosted by a separate payment processor. Use exact trusted origins, model IDs, amounts, currency and redirect addresses. Set a lifetime per-currency reservation ceiling using `max_total_minor` before first use. Keep the policy file free of secrets, root-owned and readable by the service user. Independently verify the application's public signing key. Run from `/opt/gatebykey` using an absolute policy path. Confirm the exact provider origin independently of the policy file. The command below illustrates an OpenAI API policy. Enter a test credential when prompted or add the sealed file path after the policy path, before the option.

```sh
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost trust ACCOUNT_UUID APP_PUBLIC /etc/gatebykey/policy.json --allow-origin https://api.openai.com
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost check
```

5. As root, edit `/etc/gatebykey/network.json` (root-owned, mode 0600). Replace the DNS example with your actual resolver. List exact hosts that may follow DNS changes. Include the gateway and each active provider origin, excluding checkout redirects. This example assumes a chat grant for api.openai.com.

```json
{"dns":["192.0.2.53"],"https":[],"https_hosts":["gatebykey.com","api.openai.com"]}
```

For manual pins, omit the corresponding names and put **all** their addresses in `https`. Addresses in this field remain approved until removed. Use `bash /opt/gatebykey/setup.sh --network`. Inspect `/etc/gatebykey/guard.nft`. On first use it only prepares the file. Subsequent runs update a live table atomically. See [network operations](OPERATIONS.md#network-and-alerts).

6. From a tested **local recovery console**, run `bash /opt/gatebykey/setup.sh --lock`. Type `LOCK-VDS` to block new incoming TCP/UDP and forwarding for three minutes. The connector must complete a relay poll. Check the console and service. Run `bash /opt/gatebykey/setup.sh --confirm-lock` there within three minutes to enable protection at boot and mask SSH. Otherwise the trial ends and removes its table. To cancel immediately run `bash /opt/gatebykey/setup.sh --cancel-lock`. Never use SSH for activation.
7. Verify `systemctl status gatebykey-guard gatebykey`, `nft list table inet gbk_node` and `ss -lntu` locally. Test with synthetic data from your project. Reboot while you have console access and check again. For incident response and recovery see [SECURITY.md](SECURITY.md).

The agent accepts signed jobs via the GateByKey relay. To review the boundary, start with [polling](gate_connector/node.py), [operation checks](gate_connector/secure.py), [local policy](gate_connector/policy.py) and [provider execution](gate_connector/executor.py).

[Apache License 2.0](LICENSE)
