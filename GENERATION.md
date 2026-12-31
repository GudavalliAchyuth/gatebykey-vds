# ContentGenerator API

Experimental support in main for [ContentGenerator](https://contentgenerator.aigirlfactory.com/docs/api) with a customer API key. Model discovery and cost estimates are read-only. Paid text-to-image and text-to-video jobs require a separate owner signature for each request. Job status and file ranges are restricted to jobs created on the same binding. We tested the protocol with synthetic accounts and a simulated upstream. No live paid generation was used for this release.

## Claude Code

> Follow https://github.com/anshin000/gatebykey-vds/blob/main/GENERATION.md to connect ContentGenerator through GateByKey Cloud Free. Identify the existing model from non-secret code. Set up read-only access and verify storage. I will enter the provider key and authenticator code in the local window. Never inspect credentials, files under .gatebykey, clipboard or screen. Stop before any paid operation. Never create or use my approval key.

> Подключи ContentGenerator через GateByKey Cloud Free по https://github.com/anshin000/gatebykey-vds/blob/main/GENERATION.md. Определи модель по коду без доступа к секретам. Подключи режим без списаний и проверь хранение. Я сам введу ключ и код в локальном окне. Не читай экран, буфер обмена, секреты и файлы привязки. Остановись перед платными операциями. Ключ подтверждения создаёт и использует только владелец.

## Cloud setup

Use the [Cloud prerequisites and owner controls](INTEGRATIONS.md#agent-procedure) and set `gbk` to an absolute, trusted checkout of main. Run commands from your application root. Use your own provider account and a separate restricted key. The Cloud worker decrypts it during approved operations. The minimum read-only API scope is `models:read`. Choose explicit supported text-to-image or text-to-video model IDs from the provider. Examples below use a sample video model. Omit a modality to disable it.

```sh
python -IB "$gbk/catalog.py" register contentgenerator --video-model wan_30_t2v
python -IB "$gbk/catalog.py" check contentgenerator
```

Registration and storage checks make no provider call. To contact the provider for a non-billable lookup, send one JSON object on stdin to `python -IB "$gbk/catalog.py" invoke contentgenerator`.

```json
{"action":"models"}
```

```json
{"action":"estimate","type":"video","model":"wan_30_t2v","duration_seconds":5}
```

## Owner-approved generation

1. On a separate trusted machine with PyNaCl, the owner runs `python -IB generation.py new-key /private/owner/media.key` in the verified checkout. Use a private directory with mode 0700, outside repositories and inaccessible to the app and agents. Only the public hex value may leave the owner machine.
2. Before enrollment decide the enabled models and the per-job and rolling 24-hour **estimate limits in credits per binding**. Include `--approval-public PUBLIC_HEX --max-credits N --daily-credits M` on registration. Defaults disable paid jobs. Changing policy requires a fresh grant. Check the approval key fingerprint on the local screen. Authorize only necessary scopes on the provider key, such as `video:generate`, `jobs:read`, and `assets:read`. Retain the provider's own spending controls.
3. Call `python -IB "$gbk/catalog.py" plan contentgenerator` with the request on stdin. The returned plan contains the prompt, binding, credits and USD estimate. Protect the file and pass it privately to the owner.

```json
{"type":"video","model":"wan_30_t2v","duration_seconds":5,"prompt":"A blue paper boat on a pond"}
```

4. Only the owner runs `python -IB generation.py approve /private/owner/media.key < plan.json > approved.json` in a trusted terminal. Verify the destination account and node, request, exact estimate and currency on screen. Reject unexpected plans. The approval lasts 120 seconds. Protect both files and remove them after use.
5. The app submits once with `python -IB "$gbk/catalog.py" submit-approved contentgenerator < approved.json`. This is the billable operation. No automatic retries. Before sending, the executor checks the signature, re-quotes and durably reserves credits. An uncertain reply retains the reservation. Reconcile an unknown outcome in the provider dashboard before authorizing any replacement. REST does not lock the quoted price between calls. A higher reported charge sets `estimate_exceeded` and increases the reservation. Provider charges can therefore exceed estimates.
6. Use `invoke` for `{"action":"status","job_id":"cgjob_71"}` and `{"action":"asset","asset_id":42,"offset":0}` with actual returned IDs. Decode the base64 data, advance by 20,480 bytes until total size is reached and check each offset. The upstream must support HTTP range requests. Each request counts towards the shared Cloud quota. For large files use the provider cabinet.

Only one output, an explicit model and a text prompt are supported. Do not send arbitrary headers, URLs, source files, callbacks or provider options. Image requests omit duration. A paid request can time out while the provider processes it.

## Owner-operated VDS

Use main on both ends. The released VDS archive predates this protocol. The existing managed relay does not route these jobs. Provide an authenticated transport for sealed packets to your node, with no new public listener. Restrict its account to the fixed exchange command and keep shell access separate.

Grant the application its own signing key using the [normal owner trust flow](docs/providers.md). The policy below is read-only. The owner pins the exact HTTPS origin separately and enters the API key only on the node. To allow paid calls, set the verified independent public key in `approver` and positive estimate limits in `limit` and `daily`.

```json
{"provider":"contentgenerator","operation":"media","origin":"https://contentgenerator.aigirlfactory.com","max_calls":100,"policy":{"models":{"video":"wan_30_t2v"},"limit":0,"daily":0,"approver":""}}
```

The off-node Core client `generation.py seal /private/app.key` reads a JSON object with `binding` (public tenant, project, node and account), `body` and optional `order` from stdin. Send only its sealed output to `python3 -EsB -m gate_connector.selfhost exchange` running under the connector identity in /opt/gatebykey. Return the signed reply. Feed `binding`, the sealed packet as `sent` and signed `reply` to `generation.py open /private/app.key` using Python 3.12+ with `-IB`. For paid jobs, create the owner plan via `generation.draft(binding, request, quote)` after a signed estimate. Use the same approval step as Cloud and add the binding to the approved envelope. No provider key enters the application or Core.
