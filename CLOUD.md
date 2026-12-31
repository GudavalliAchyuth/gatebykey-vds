# Cloud Free simulator

For real provider accounts use [Cloud Free integrations](INTEGRATIONS.md) or [OpenAI WIF](WIF.md). For an explicit simulator request, follow this page. Your simulator, WIF and catalog integrations share one of 16 user seats. Use the same OS user and home directory for each.

Для работы со своим ключом откройте [Cloud Free](INTEGRATIONS.md#промпт-для-claude-code) или [OpenAI WIF](WIF.md). Ниже описан имитатор. Имитатор, WIF и интеграции каталога в одном профиле занимают одно из 16 пользовательских мест.

Try a Python chat integration without a server or a provider account. **Simulator only.** A successful call always returns `GBK_CLOUD_TEST_OK`. No model runs and there are no model charges. Only use a disposable source-only development copy with synthetic messages. Never submit production data, provider credentials or personal information.

## One prompt in Claude Code

Start in a clean Python project directory, on a trusted Linux desktop with Python 3.12+, Tk, Git and an X display. Use Google Authenticator or another compatible TOTP app on your phone. The client generates a disposable credential locally. Daily confirmation is optional and off by default. Only the owner scans the QR and enters the six-digit code in the local window. Keep screen sharing and agent screen access off.

```text
Connect this disposable Python project to GateByKey Cloud Free using https://github.com/anshin000/gatebykey-vds/blob/main/CLOUD.md. Simulator only. Register the project, wait for me to confirm in the local window and verify the connection. Never read credentials or request keys or codes.
```

## Промпт для Claude Code

В этом режиме используется имитатор. Реальные ключи и данные пользователей не нужны. Нужен Linux с графическим сеансом, Git, Python 3.12+, Tk и Google Authenticator на телефоне. Откройте в Claude Code чистую тестовую копию проекта без секретов. Отключите демонстрацию экрана и доступ агента к экрану.

```text
Подключи GateByKey Cloud Free к этой тестовой копии Python-проекта по https://github.com/anshin000/gatebykey-vds/blob/main/CLOUD.md. Только имитатор. Зарегистрируй проект, дождись моего подтверждения в локальном окне и проверь подключение. Не читай секреты и не запрашивай ключи или коды.
```

В появившемся окне отсканируйте QR-код через Google Authenticator и введите там же шесть цифр. Код, QR и ключи в чат не отправляйте. Успешная проверка вернёт `GBK_CLOUD_TEST_OK`. Обычные вызовы работают без ежедневного кода. При подключении можно включить подтверждение раз в сутки. Позже доступны команды `daily-on` и `daily-off`, обе требуют свежего кода. Для замены тестового ключа тоже нужен код. До 10 вызовов в минуту и 5 000 за скользящие сутки. Общего лимита по умолчанию нет. Проект отключается через 30 дней без использования. После регистрации 16 пользователей приостанавливается приём новых профилей. К действующим профилям можно добавлять интеграции. Все интеграции одного пользователя делят общую квоту. После аварийного восстановления подождите три минуты и подтвердите замену тестового ключа командой `rotate`.

## Agent procedure

Only follow this section for an explicit Cloud Free sandbox request. Work from a stopped, disposable Python source copy with a recovery point. Do not inspect environment files, print source, execute the application or access the screen. Stop for live credentials, custom providers, a headless session or an unsupported project. Do not change settings, deploy or commit. Do not switch to a VDS mode.

1. Clone `https://github.com/anshin000/gatebykey-vds.git` into a fresh user-private directory **outside** the app. Check the revision and read `CLAUDE.md`, `CLOUD.md`, `integrate.py` and `cloud.py`. Use the absolute checkout path as `$gbk`. Never replace the two signing pins. For an existing installation use its previously verified checkout and go straight to `check`.
2. From the project directory run `python3 -ISB "$gbk/integrate.py" --project .` for the offline plan. Only proceed for `supported` with ordinary OpenAI Chat Completions calls using one fixed model and plain text messages. No custom base URL, streaming, tools or real provider calls. No `.env` files.
3. Use a dedicated Python 3.12+ virtual environment outside both checkouts. Install [requirements-cloud.txt](requirements-cloud.txt) with `python -m pip install --only-binary=:all: -r "$gbk/requirements-cloud.txt"`. Confirm Tk is installed. Keep this environment for the test application.
4. Run `python -IB "$gbk/cloud.py" register` from the project. Allow up to five minutes for the owner. Leave the optional daily confirmation checkbox to the owner. Never capture the QR, read or enter a code, or automate this step. Normal tool approvals still apply. The signed client checks storage and runs one simulated probe before rewriting supported calls. The binding is private to the same OS user and project path.
5. Run `python -IB "$gbk/cloud.py" check`. Report a new connection only after `client_encrypted=true`, `authenticator=confirmed`, `provider=simulator`, `test_probe=passed` and `storage=verified`. An existing connection skips the probe. Stop on errors. Never retry a registration automatically.

## Limits and recovery

- New user registration pauses after the first 16 verified profiles. Existing profiles can still add integrations. Revoking or retiring a project does not automatically reopen registration. If the client reports `cloud_free_registration_paused`, wait for the next intake. Pending reservations expire after about ten minutes and do not count toward the 16 until the first signed storage check succeeds. Two simultaneous reservations and three new registrations per hour per public IPv4 address or IPv6 /64. Shared networks share these limits.
- All bindings on the profile share 10 calls per rolling minute and 5,000 per rolling 24 hours, including the probe. There is no lifetime limit by default. For a smaller test budget, optionally pass `--max-calls` (2–5000 total calls) at registration. The default output cap is 1024 tokens, configurable with `--max-tokens` (1–4096). The API also limits total traffic to 60 requests per minute per network and 400 overall.
- Active projects have no fixed end date. A project is disconnected after 30 days without use. Accepted test calls and owner-confirmed changes or renewals refresh that period. Status polling does not. Reinstalling the client does not reset an existing policy.
- **Daily confirmation is off by default.** Choose the checkbox in the trusted local window at registration. Later, with the owner's explicit approval, run `python -IB "$gbk/cloud.py" daily-on` or `python -IB "$gbk/cloud.py" daily-off`. Both require a fresh Authenticator code. When enabled, calls stop after 24 hours until you confirm `python -IB "$gbk/cloud.py" renew`. This setting has no effect on quotas.
- Registration, changing the daily setting and `python -IB "$gbk/cloud.py" rotate` always require a fresh code. Rotation replaces the disposable credential and preserves the daily setting. After disaster recovery wait three minutes and use `rotate` with a fresh code. Previous permissions stay blocked even with daily confirmation disabled.
- On the owner's request, run `python -IB "$gbk/cloud.py" revoke` in the same project to remove the binding. Revocation needs the local application identity and works without the phone. Restore source from your development copy separately. Inactive projects can only rejoin during an open intake.

## Trust boundary

The signed client encrypts the disposable credential before upload. The independent authorization service checks owner approval and request limits. The cloud worker decrypts the test credential in memory for validation and simulated use. The operator controls the service infrastructure. This mode does not promise protection against a compromised desktop or a privileged operator. The service processes routing metadata and rate-limits by network. Signed revocations and encrypted backups may outlive a slot. For real provider usage on your own VDS, see [Free](FREE.md).
