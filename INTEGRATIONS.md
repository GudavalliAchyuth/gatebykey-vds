# GateByKey Cloud Free · customer keys

No VDS required. Your app signs operations. The local owner window encrypts your provider credential before upload. Cloud stores the ciphertext in OpenBao. A separate service checks each request. **A Cloud worker can decrypt the credential and read the payload while validating or executing an authorized operation.** Your provider bills your own account. For OpenAI you can also choose [WIF](WIF.md) without a long-lived API key. For a practice run choose the [simulator](CLOUD.md).

## One prompt for Claude Code

```text
Connect this project's supported providers to GateByKey Cloud Free using https://github.com/anshin000/gatebykey-vds/blob/main/INTEGRATIONS.md. Identify providers from code without accessing secrets. Replace direct calls with signed Cloud calls and verify storage without paid requests or payments. I will enter credentials and codes in the local window. Never inspect the screen, clipboard, environment files or binding files.
```

## Промпт для Claude Code

```text
Подключи нужные этому проекту интеграции через GateByKey Cloud Free по https://github.com/anshin000/gatebykey-vds/blob/main/INTEGRATIONS.md. Найди провайдеров по коду без доступа к секретам. Замени прямые вызовы на подписанные вызовы Cloud и проверь хранение без платных запросов и платежей. Я сам введу ключи и коды в локальном окне. Не читай экран, буфер обмена, .env и файлы привязки.
```

Свой VDS не нужен. Ключ вводит владелец, только в локальном окне. Клиент шифрует его до отправки. Cloud хранит шифротекст в OpenBao и отдельно проверяет разрешение на каждый запрос. Обработчик Cloud получает доступ к расшифрованному ключу провайдера и данным во время проверки или выполнения операции. Секреты приложения для подписи остаются у вас. Расходы у провайдера оплачиваете вы. Для OpenAI есть [WIF](WIF.md). [Имитатор](CLOUD.md) работает без ключей.

В бесплатной бете первые 16 подтверждённых подключений делят общий лимит мест. Одна привязка обслуживает одного провайдера в одном каталоге проекта. На привязку доступно 10 вызовов в минуту и 5 000 за 24 часа. После 30 дней без использования доступ отключается. Регистрация после 16 подключений остаётся на паузе. Ежедневный код можно включить по желанию. Для смены ключа нужен новый код. Проверка хранения не подтверждает работоспособность ключа у провайдера.

## Operations

| Provider ID | Supported operation | Configuration |
| --- | --- | --- |
| `openai`, `minimax`, `zai`, `deepseek`, `arliai` | Plain-text chat completions | One fixed model, up to 4,096 output tokens |
| `stripe` | One-time Checkout Session | Card checkout |
| `betatransfer` | Payment link via merchant.betatransfer.io | API key and API secret, payment system |
| `onecapital` | Order with payment link | Customer details required |
| `nowpayments` | Hosted invoice | API key |

This is the reviewed [catalog](https://github.com/anshin000/gatebykey-providers/tree/v0.1.0-rc.2) for the beta. New entries require a reviewed transport and destination. Model availability and provider-specific requirements vary. The beta was tested with simulated responses. It does not expose arbitrary HTTP, streaming, tools, payouts or refunds.

## Agent procedure

1. From a stopped source checkout with a rollback point, inspect supported call sites only. Never read credentials, QR codes, screens, clipboard, process environments or private state. Use an existing verified connector checkout outside the app or clone https://github.com/anshin000/gatebykey-vds.git into a new private directory there. Set gbk to its absolute path. Record its commit. Use a dedicated Linux desktop environment with Python 3.12+, Tk, X and Git. Install the pinned client dependencies in a dedicated virtual environment using `python -m pip install --only-binary=:all: -r "$gbk/requirements-cloud.txt"`. Use its absolute Python path and the absolute path to the checkout throughout. Never replace the public pins.
2. Keep the same provider, model and operation. If the project needs unsupported behavior, report it before registration. Get the owner's payment limits, return and callback URLs if not already specified. Never infer a live merchant, order or spend limit. Use a dedicated restricted credential per binding. Set spending limits with the provider. A call quota does not cap the invoice.
3. From the app root, register once per approved provider. The examples below use sample values. The user confirms on the desktop with Google Authenticator. No real request goes to the provider during setup. Do not retry failed enrollment automatically.

```sh
python -IB "$gbk/catalog.py" register deepseek --model deepseek-chat --max-tokens 256
python -IB "$gbk/catalog.py" check deepseek

python -IB "$gbk/catalog.py" register stripe --currency EUR --max-minor 5000 \
  --success-url https://shop.example/ok --cancel-url https://shop.example/cancel \
  --callback-url https://shop.example/hook
python -IB "$gbk/catalog.py" check stripe
```

4. Wire the app to execute the following command as a subprocess with an argument array and the same working directory and OS user. Use UTF-8 JSON on stdin. The app can be written in any language that can run this client. Never pass a credential or customer data on the command line. Check for exit code 0 and `state=completed`. Disable direct-provider fallbacks. Test with a stubbed subprocess. **Do not run a real invoke during integration.** Only report verified storage after `check` succeeds and separately report the code and tests changed.
5. The owner should revoke any old credentials previously stored in app code or deployment secrets. Removing a reference alone leaves old copies usable. For a different deployment user or machine, register from that environment instead of committing or copying private state.

### Runtime contract

- Chat uses `python -IB "$gbk/catalog.py" invoke deepseek` and an input such as `{"model":"deepseek-chat","max_tokens":64,"messages":[{"role":"user","content":"Hello"}]}`. Read `result.text` and `result.usage`. Model IDs must match the registration exactly.
- Checkout uses `python -IB "$gbk/catalog.py" invoke stripe --order "$order_id"`. Supply a durable unique 32-character lowercase hexadecimal order ID and `{"amount_minor":1200,"currency":"EUR"}`. Use currencies with two decimal places. BetaTransfer also requires `payment_system`. OneCapital also requires `email`, `first_name`, `last_name`, `birthday` (YYYY-MM-DD) and `customer_id`. Read `result.checkout_url`. Keep order state and verified payment notifications in your payment backend. A link or redirect never proves payment. Reconcile any uncertain outcome with the provider before another attempt. Keep the same order ID.
- Owner controls use `python -IB "$gbk/catalog.py" ACTION PROVIDER`. Use `rotate` for replacement, `daily-on` or `daily-off` for optional daily approval, `renew` to renew approval and `revoke` to disconnect immediately. Revoke a compromised credential at the provider too. If a restored binding is locked, rotate after recovery. Keep the private signing material in `~/.gatebykey/catalog` outside the app and away from agents. Anyone with the app credentials can request allowed operations.
- Each provider binding consumes one of the first 16 slots across Cloud modes. Enrollment pauses after 16 admissions, even after revocation. Up to 10 attempts per minute and 5,000 per rolling 24 hours per binding. Optional `--max-calls` sets a lifetime cap. After 30 days without use the binding is disconnected. Encrypted backups can contain earlier ciphertext during retention. A coordinated backup can briefly interrupt the service every six hours. The client retries the public SDK download only. Never blindly retry a provider request.
