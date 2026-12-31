# Trust and recovery

## Cloud Free

[ContentGenerator](GENERATION.md) defaults to read-only. Keep the independent approval key on a trusted device outside the application. Check the exact prompt, binding and estimated credits before signing. A signed estimate does not lock the provider price. The worker verifies paid requests after opening the encrypted input. A compromised worker with a decrypted provider key could bypass these checks. Use provider-side spending controls.

The owner enters provider credentials and TOTP codes in a local window. The client encrypts the credentials to the allocated worker identity and sends the code to a separate approval service in its own encrypted envelope. Cloud stores sealed credentials in OpenBao. The worker decrypts them for validation and permitted requests. A privileged operator, a compromised worker during a grant or an attacker on the owner desktop may access live secrets. Use scoped credentials and provider spending limits. A stolen application signing key and token can authorize permitted calls. Revoke at GateByKey and at the provider. Backups can retain earlier encrypted state. [WIF](WIF.md) uses short-lived tokens instead. [Simulator mode](CLOUD.md) uses disposable values.

The local profile signing key authorizes new bindings for one user. Keep it separate from source code. Each binding has independent signing material, an encrypted credential and its own authenticator entry. Workloads of the same user share a worker identity and rolling limits. Separate customers must use separate profiles.

## Internal security audit

On 31 December 2026, we completed an internal security audit of GateByKey Cloud and the VDS connector. The review covered [connector revision 5374df3](https://github.com/anshin000/gatebykey-vds/tree/5374df364cd8a3d5d431290867c4ec672c62fdd2) and the [pinned provider catalog](https://github.com/anshin000/gatebykey-providers/tree/d11e74e90120d7279d525ef8206d644a3cbaec8d).

- In an isolated environment with synthetic credentials, we checked access across separate Cloud profiles. Requests for another profile’s credentials, jobs or files were denied. Revoking one connection left the others usable.
- We checked owner approval for paid generation. A changed prompt, a changed estimate or a replayed approval did not start a new job in the simulation. We corrected how reported cost overruns count against the next reservation and added a [regression test](tests/test_media.py).
- In the live Cloud service, we registered and revoked temporary connections and checked authenticator confirmation with synthetic credentials.

The review used simulated provider responses for paid operations. Actual charges can exceed estimates. Keep spending limits at the provider. This was an internal assessment by the project, without an independent penetration test.

## Your VDS

Use a dedicated server. Review the installer and source through a trusted channel. Keep system updates, DNS, clock synchronization and the provider recovery console under your control.

* **At rest.** Each credential file is encrypted to the node. The same server holds the node key. This is file-based storage. A privileged VDS or hypervisor operator can access live secrets. Keep private state and backups out of version control.
* **At the relay.** Chat content is encrypted between the application and node. The relay sees request metadata and can delay or interrupt service. The provider handles the prompt. Checkout order fields are visible to the gateway. A checkout URL alone is insufficient to confirm payment.
* **Policy.** Approve provider origins independently. Never accept arbitrary endpoint URLs from a caller. The local quota counts reserved attempts. Check actual spending with your provider. Keep the SQLite journal across restarts and reconcile uncertain orders before retrying.
* **Network.** The connector initiates connections. The [firewall](system/guard.nft) allows loopback, replies and IPv6 neighbor/router discovery. Outbound rules allow only explicitly configured IPs on DNS and HTTPS ports for the service UID. A shared IP can serve multiple tenants, and a local DNS resolver can itself contact other servers. Approved DNS names can refresh every five minutes. Manual pins need operator updates. A delayed or failed DNS lookup can interrupt service. Rules become active only at lockdown. The installation and initial pairing happen before then. Ensure other firewall managers cannot clear the table. The configuration assumes a dedicated machine with static addressing.
* **Service isolation.** Inspect the [unit](system/gatebykey.service) and verify the host supports its sandbox settings. See the [Debian service execution manual](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html) and the [nftables manual](https://manpages.debian.org/trixie/nftables/nft.8.en.html).

## What reviewers can verify

* [Node operations](gate_connector/node.py) accept only the fixed GateByKey origin for pairing, polling and completion. A relay profile does not install permissions. Provision grants using the local console.
* [Local validation](gate_connector/local_policy.py) runs before the secret prompt and when grants are loaded. The public application signing key and approved provider origin must arrive through trusted channels. Verify the node public key independently on the application side.
* [Signed operations](gate_connector/secure.py) bind the approved request to its project, account and node. [Executor](gate_connector/executor.py) reserves an attempt before sending. Signed checkout orders and chat use different formats. BetaTransfer requires its provider-specific authentication format, including a token in the outbound URL. Do not record URLs at TLS termination or in debug logs. Response filtering checks literal credential matches as an additional safeguard. Do not rely on it to detect arbitrary transformations by a provider.
* The service can read the credentials it uses. Filesystem isolation reduces its ability to change persistent identity and grants. It cannot stop code already controlling an authorized process from using its access. Protect the application, the VDS, the host operator account and backups separately.
* A previously authorized application can consume the remaining allowed quota if compromised. Use independent provider-side limits, separate credentials per project and independent alerts. Stop the node before revoking a local grant. A running request may already have reached the provider.
* The Python and namespace tests cover specific behavior using synthetic data. They cannot establish the behavior of a remote service, guarantee the integrity of a distribution channel or prove security against a hostile hypervisor.

## Recovery

See the [operations guide](OPERATIONS.md) for verified updates, encrypted backups and the restore hold. Treat access to the recovery key plus archive as full access to the node at that point in time. Keep them separately. An old journal cannot rule out transactions that occurred later.

Keep console access. Stop the node with `systemctl stop gatebykey` before local revocation. From `/opt/gatebykey` run `runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.selfhost revoke ACCOUNT_UUID`. Revoke the grant in your project and rotate affected provider credentials. Preserve the journal. Recover a compromised server from a trusted image.

If you must restore management access, use the independent console and establish a separate upstream firewall allowing only your management address first. Disable the node and guard with `systemctl disable --now gatebykey-watch.timer gatebykey gatebykey-guard`. The table stays active until reboot or explicit removal via `nft delete table inet gbk_node`. Restore only the management service you previously used after verifying its authentication and the upstream filter. Never flush unrelated firewall tables.

## Provider records

A catalog is data. The [local policy](gate_connector/provider_catalog.py) independently verifies built-in routes. A signed community record can describe a new compatible chat service. It cannot replace a built-in service, supply headers, request another account, select a signing algorithm or load a plugin. Verify the catalog key, digest and actual provider origin independently. An operator who approves the wrong service can still grant it their own data.

The connector checks the current local policy and the presence of the credential file again after polling. A revoked grant cannot fetch a cached reply. A request already handed to a provider can still complete. Stop submissions and drain the connector before changing local permissions. Keep the provider-side revocation procedure available.

The connector checks the connected TLS peer address before sending HTTP data. It refuses private, local, multicast and IPv4-mapped addresses. DNS and TLS connection establishment occur first. Maintain the dedicated VDS firewall and review every provider host independently. A public address alone does not establish a provider's trustworthiness.

New grants bind the account credential to the chosen provider, protocol, destination, checkout host and application signer. Legacy unbound grants still depend on the integrity of their local policy. Re-enroll with a fresh account and rotate credentials to gain this binding. An attacker controlling the node or an application that puts secrets into a prompt is outside this guarantee.

BetaTransfer's existing legacy protocol uses MD5 and a URL token. Do not copy that mechanism into new integrations. For deployments that prohibit either, keep the BetaTransfer grant disabled. Neither catalog membership nor a checkout link confirms a payment. See [provider setup and restrictions](docs/providers.md).

## Reporting a vulnerability

Use **Security → Report a vulnerability** if the repository has private reporting enabled ([GitHub instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately)). Otherwise report privately to the operator who supplied the deployment. Include the version and steps using synthetic data. Omit real credentials, packets, orders and logs from public reports.
