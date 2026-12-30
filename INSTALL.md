# Install GateByKey VDS on Debian 13

[Overview](README.md) · [Operations](OPERATIONS.md) · [Security](SECURITY.md)

Use a fresh dedicated test server with systemd, static network configuration and a recovery console. Start with synthetic credentials. Keep a working administrator login independent of SSH. Use [maintenance](OPERATIONS.md#backup-and-update) for an existing node.

> [!WARNING]
> Confirming the firewall trial disables SSH and blocks new inbound TCP/UDP connections. Test your provider's console and recovery boot path first. Never activate lockdown through SSH. Do not use a shared host, router or container server.

## 1. Review the build

Check that networking survives a reboot without DHCP. Review [setup.sh](setup.sh), [the systemd units](system/) and [the firewall template](system/guard.nft). Verify the release and its signing key through a trusted channel before running anything as root.

GitHub's automatic source ZIP has a different layout from the update package. For an independent test build, review the checkout and run this on a trusted build machine.

```sh
git archive --format=zip --prefix=gatebykey-vds/ -o release.zip HEAD
```

[Sign and verify the release](OPERATIONS.md#verify-the-release). Use a separate signing machine and keep the private signing key off the VDS. The CI test key is temporary. Do not trust it for updates.

## 2. Install the node

On the VDS, from the verified, unpacked `gatebykey-vds/` directory, run as root.

```sh
bash setup.sh --plan
bash setup.sh --install
```

This installs the Debian dependencies, creates a dedicated service account and generates a new node key. SSH and the firewall are unchanged at this stage. Check that the host receives security updates. [Pin the trusted release key](OPERATIONS.md#verify-the-release) for future updates.

## 3. Pair with a project

[Register a project](https://gatebykey.com/register/) and issue a one-time pairing code. Substitute the tenant and project UUID from the dashboard. Enter the code only at the hidden prompt.

```sh
cd /opt/gatebykey
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost join TENANT PROJECT_UUID
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost show
```

Compare the displayed public key with the one in the dashboard before accepting it. Verify the node identity independently on the application side.

## 4. Authorize one provider

Start with [chat](gate_connector/chat.example.json), [Stripe](gate_connector/stripe.example.json) or [BetaTransfer](gate_connector/beta.example.json). Save your edited policy as `/etc/gatebykey/policy.json`. Make it root-owned and readable by the service user. Do not include any credentials.

- Replace all sample domains and model IDs. Independently confirm the provider origin and the application's public signing key.
- For payments, check the amount, currencies, return URLs and any callback URL. Set the lifetime reservation limit per currency with `max_total_minor` before first use.
- Use the account UUID and verified application public key for this grant. The application and node must have different keys.

The following example assumes the chat profile uses `https://api.openai.com`. Run from `/opt/gatebykey`. Enter a test credential when prompted. To import a sealed credential instead, add the path to the readable sealed file after the policy path and before `--allow-origin`.

```sh
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost trust \
  ACCOUNT_UUID APP_PUBLIC /etc/gatebykey/policy.json --allow-origin https://api.openai.com
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost check
python3 -IB /opt/gatebykey/maintenance.py grant-digest
```

Save the last line of the digest output in an independent record outside the VDS and its backups. Update the record each time a grant changes. [Recovery requires that record](OPERATIONS.md#restore-to-a-clean-vds).

## 5. Approve outbound destinations

Edit `/etc/gatebykey/network.json` as root. Keep it root-owned with mode 0600. Replace the documentation address below with the resolver this server actually uses. Include the gateway and each active provider origin. Exclude checkout redirect hosts.

```json
{"dns":["192.0.2.53"],"https":[],"https_hosts":["gatebykey.com","api.openai.com"]}
```

The node can follow DNS changes for the exact approved names. For manual pins, omit those names and put **all** their addresses in `https`. The client IP allowed to submit jobs is a separate dashboard setting.

```sh
bash /opt/gatebykey/setup.sh --network
cat /etc/gatebykey/guard.nft
```

The first run prepares the plan. Subsequent runs update a live table immediately. Review [network checks and alerts](OPERATIONS.md#network-and-alerts).

## 6. Run a three-minute firewall trial

From the tested **local recovery console**, start the trial and type `LOCK-VDS` at the confirmation prompt.

```sh
bash /opt/gatebykey/setup.sh --lock
```

The node must complete a relay poll. Check console access, the service and the actual rules.

```sh
systemctl status gatebykey-guard gatebykey
nft list table inet gbk_node
ss -lntu
```

To cancel immediately use `bash /opt/gatebykey/setup.sh --cancel-lock`. Without confirmation the trial expires and removes the temporary table.

**Only after verifying console access**, run the following command within three minutes to persist the firewall and mask SSH.

```sh
bash /opt/gatebykey/setup.sh --confirm-lock
```

## 7. Check the first reboot

Test with synthetic data. Reboot with the recovery console available. Repeat the service and network checks, then verify the saved plan.

```sh
python3 -IB /opt/gatebykey/netcheck.py verify
systemctl is-active gatebykey-guard gatebykey gatebykey-watch.timer
systemctl is-enabled ssh.service ssh.socket
```

Expect the GateByKey units to be active and installed SSH units to be masked. Review [recovery instructions](SECURITY.md#recovery), rehearse an [off-node restore](OPERATIONS.md#restore-to-a-clean-vds) and complete the [live credentials checklist](OPERATIONS.md#before-using-live-credentials).
