# GateByKey Connect preview

For **free registration on your own VDS**, start with [FREE.md](FREE.md). The operator flow below is for delegated access and existing rentals.

One Claude Code prompt connects a stopped Python text chat app to one online project. The project owner signs in with MFA and approves a single app. An operator on a separate trusted machine authorizes the profile. The operator can pre-authorize it before the prompt. No provider credential or owner key goes into the prompt, app source or portal.

## Application and agent

Only use this flow for an explicit live connection. For offline preparation see [CLAUDE.md](CLAUDE.md). For an existing credential transfer use the [separate migration](integrations/migrate/README.md).

1. Work in a stopped, recoverable checkout on the POSIX host and OS account that will run the app. Use its Python 3.12+ environment with PyNaCl 1.6.2. If absent, install the pinned wheel only in a trusted, isolated app environment with permission. Never use a global install. Keep normal tool approvals. Avoid production and development directories containing secrets. A process running as the same user can read the app binding. Use an isolated agent or a restricted command runner if it must be inaccessible to the agent.
2. Clone the supplied repository outside the app to a fresh directory, record the revision and inspect CLAUDE.md, CONNECT.md, integrate.py and connect.py. Check any requested revision before running commands. Never execute app code, inspect .env, read private binding files, pass secret values, start billing or perform operator steps. Do not send project files to the service. Start once from the app root with the approved mode. Only the Studio mode needs the public node pin provided independently by the operator.

```bash
gbk=$(mktemp -d)
git clone --depth 1 https://github.com/anshin000/gatebykey-vds.git "$gbk"
git -C "$gbk" rev-parse HEAD
# Review the checkout, then choose just one of these two commands.
python -IB "$gbk/connect.py" start --mode rented
python -IB "$gbk/connect.py" start --mode studio --node <public-node-hex>
```

3. Show the code and https://gatebykey.com/connect/ immediately to the owner. Never include a code in a public issue or URL. Wait for authorization using the same checkout and interpreter. Repeat the finish command only while it returns `pending` (browser) or `approved` (installer). The code lasts 15 minutes. An owner may decline in the portal. Use `cancel` on explicit cancellation. Never run two finish commands concurrently.

```bash
python -IB "$gbk/connect.py" finish --wait 45
```

4. Report success only when the result says `connected`, `probe=passed`. Report the request ID, revision and file count. A second finish is a local check and reports `already_configured`. It never repeats a probe. Stop on any error or unexpected state. If the result is uncertain, check the project grants and journal before creating another request. A network failure during confirmation can require manual revocation.

**Scope.** The app must use the [supported Python calls](CLAUDE.md) with one literal model name and optional literal token limits. The default ceiling is 1,024 tokens per response and 100 total calls, including one potentially billable probe. The operator and owner must approve these limits. Use `--max-calls`, `--max-tokens` or `--key-name` on start only. The portal sees the model identifier, public keys, limits, timestamps, route and egress IP. The probe sends only “Reply OK.”. Unsupported code stops before authorization.

The private SDK, app signer and scoped grant live under `~/.gatebykey/apps/`. Only the binding ID is added to the app alongside the adapter. Do not set GBK_APP_HOME, GBK_SDK_DIR or GBK_TRANSPORT for automatic activation. Keep the same home, user and dependency environment at runtime. A deployment to a different machine needs separate authorization. The old provider credential is never read or removed. Review other consumers and rotate or retire it separately. The tool does not restart services, deploy or commit files.

### Interrupted setup

Keep the same local home until cancellation is confirmed. If the probe fails or the cancellation reply is lost, inspect the dashboard and request journal before retrying. Run `python3 -IB connect.py cancel` from the project directory. A pending cleanup blocks another probe. If the code expired, verify that the grant is revoked in the dashboard and reconcile any probe charges first. Only then use `python3 -IB connect.py cancel --confirmed-revoked` to remove local pending files. This command cannot revoke anything remotely.

Finish or cancel outstanding setup requests before updating the connector. A new request retains its original signed intent locally and checks the signer, code and 15-minute window before binding. Project selection still happens during dashboard approval. Verify the project and app limits there.

## Project owner and operator only

Do this outside the agent session. Use a dedicated OpenAI key with project and spending limits. Both new operator profiles call OpenAI directly from the selected VDS. Studio here means a team-operated node. Obtain the operator SDK from the authenticated dashboard, check its published checksum, unpack it in a trusted directory and use a separate Python environment with the bundled dependencies.

- **Rented VDS.** The owner keeps the private owner key offline from the agent. For a new rental use the SDK owner-key command, register the resulting SSH public key on the project page, review the subscription and pay through the normal checkout. Wait for a running, attested VDS. No subscription is created by Connect. Start the operator on the machine with the owner key. The VDS receives an owner-signed sealed profile.
- **Studio.** Use a paired, confirmed Studio server running the dashboard selfhost connector. Confirm its public key directly at the node and give the public pin to the app owner. Start the operator locally under the node account with its private home. The operator adds one local profile and signs a receipt. The public self-hosted node never accepts a remote installation command.

From the trusted SDK directory, choose the correct private home, project UUID, mode, app egress IP and model. This example authorizes exactly one matching application approved in the dashboard within 15 minutes. It trusts the dashboard for the app identity and source IP. For independent verification, replace `--accept-mfa` with `--code CODE` obtained directly from the app operator. The credential prompt is hidden. For automation, use `--credential /absolute/private/file` with an owner-only file, never a secret argument.

```bash
python -B -m gate_connector.connect_owner --mode rented --home /private/owner \
  --project "$PROJECT_UUID" --ip "$APP_EGRESS_IP" --model "$MODEL" --accept-mfa
```

On Studio, use `--mode studio --home /private/node`. For stricter ceilings pass the same limits on both sides. Check the code, source IP, signer, project, model, cost and limits in the dashboard before accepting. A pending browser approval alone never activates the app.

To undo a connection, revoke its grant in Projects, remove the corresponding VDS policy and encrypted box through the operator tools, restore the original checkout and retire the private binding. A failed probe leaves the app unchanged and requests revocation. Incomplete grants expire and the scheduled purge clears them. An installed profile can remain on the node after revocation. A node operator must remove it separately.
