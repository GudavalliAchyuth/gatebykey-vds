# Add OpenBao Transit to a VDS grant

This opt-in feature is for a VDS owner who already runs OpenBao. The default connector needs no OpenBao service, account or configuration. The public connector never contacts a studio vault.

The connector first seals credentials to the node. Transit encrypts that sealed box a second time. At delivery time, after the signed operation passes local checks, Transit returns the inner box and the connector opens it locally. A missing socket, rejected token or malformed reply stops delivery. No provider credential or request body is sent to Transit.

## Before switching

1. Use the updated connector on a dedicated Linux VDS. Authorize the grant normally. Confirm the account UUID locally. Rehearse on a disposable grant first.
2. Keep the Transit key outside the node backup. Use an independently managed unseal mechanism. A vault and its unseal credentials on the same disk do not protect against copying that disk. The running connector still sees provider credentials. Anyone controlling the running host may be able to exercise its permissions.
3. Have the vault administrator pre-create a separate non-exportable, non-derived key named `gatebykey-<account-uuid>` in a Transit mount named `transit`. Replace the entire placeholder with the canonical lowercase UUID. Keep key management and export permissions away from the node.

For initial protection use these two rules, each restricted to the exact key. For regular operation the second rule is sufficient.

```hcl
path "transit/encrypt/gatebykey-<account-uuid>" {
  capabilities = ["update"]
}
path "transit/decrypt/gatebykey-<account-uuid>" {
  capabilities = ["update"]
}
```

## Local access

Provide a root-owned directory `/run/gatebykey-openbao` with group `gatebykey`, mode `0750`. Use a protected [OpenBao Unix listener](https://openbao.org/docs/2.5.x/configuration/listener/unix/) or a trusted local proxy exposing the HTTP API on that socket. The proxy must authenticate its own upstream over TLS. Keep the node firewall unchanged.

| Path inside the directory | Requirement |
| --- | --- |
| `bao.sock` | HTTP over a Unix socket. The listener runs as root or as the socket owner. Use group `gatebykey`, mode `0660`. |
| `token` | Short-lived scoped token supplied and rotated by the operator. Regular file owned by root, group `gatebykey`, mode `0640`. |

Use a private runtime directory backed by tmpfs. Provision it on every boot before enabling delivery. Avoid root tokens, token arguments, shell history, chat, source files and permanent token files. The connector does not start OpenBao, configure its access policy or renew tokens.

## Protect an existing grant

Stop the connector and pause all grant changes. Keep an encrypted, access-controlled recovery copy. From an administrative terminal, change into the installed code directory, set `account` to the verified UUID, and run these steps separately. Stop on any failure.

```sh
systemctl stop gatebykey.service
cd /opt/gatebykey
account='<account-uuid>'
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.openbao protect "$account"
runuser -u gatebykey -- /usr/bin/python3 -EsB -m gate_connector.openbao verify "$account"
systemctl start gatebykey.service
```

The `protect` command validates the existing grant, checks a complete Transit round trip, and atomically replaces just its `.box` file. Repeating the command verifies the existing wrapper. The `verify` command checks both layers without sending a provider request. After verification switch to the decrypt-only policy. Check each protected grant before restarting after a restore.

Protection is per grant. Repeat the procedure after issuing or replacing a grant. New grants and backups created before protection retain their original format. Restoring an old box can undo this opt-in protection. Restrict access to historical copies and rotate exposed provider credentials. An old connector cannot open a wrapped grant. Keep the required Transit key versions until the corresponding data has been retired. No automatic downgrade is provided.

A Transit failure can leave an attempted delivery in the journal. Reconcile its request ID before retrying. The ordinary offline `check` command does not test vault availability.

See [Transit operations and key versions](https://openbao.org/docs/2.5.x/api/secret/transit/) and the [node operations guide](OPERATIONS.md).
