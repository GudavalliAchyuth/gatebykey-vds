# GateByKey Cloud Free · OpenAI Workload Identity Federation

OpenAI bills your own project. Use a dedicated service account and configure trust in the OpenAI organization. The app keeps a signing key. The Cloud worker obtains a short-lived access token and sees the prompt and result. This beta was exercised with simulated provider responses. A real setup makes **one billable request** after your confirmation.

## Промпт для Claude Code

```text
Подключи этот Python-проект к GateByKey Cloud через OpenAI WIF по инструкции WIF.md из https://github.com/anshin000/gatebykey-vds. Проверь совместимость, запусти регистрацию и проверку. Я сам настрою доверие и подтвержу один короткий тест в локальном окне. Не читай ключи, QR, экран, коды и файлы привязки. Не меняй модель и не используй API-ключ как запасной вариант.
```

WIF shares the same Cloud user seat and request limits as the [other integrations](INTEGRATIONS.md). Use the same OS user and home directory. A profile can have one WIF binding at a time.

## Claude Code prompt

```text
Connect this Python app to GateByKey Cloud using OpenAI WIF. Follow https://github.com/anshin000/gatebykey-vds/blob/main/WIF.md. I will configure trust and approve one short paid test in the owner dialog. Keep the model unchanged. Never read credentials, QR codes, screens or binding files. Do not fall back to API keys.
```

## Agent procedure

Read CLAUDE.md and this file. Install dependencies from requirements-cloud.txt in a dedicated environment. Work from a separate reviewed Git checkout, never from an application subdirectory. A clean Linux development copy, trusted desktop, Python 3.12+, Tk, PyNaCl, qrcode and a recovery point are required. No environment files or active provider credentials. Only the supported literal gpt-6-luna chat profile with a maximum of 256 output tokens is accepted. Do not edit the requested model. No other providers or arbitrary base URLs.

1. Run `python -ISB /path/to/connector/integrate.py --project .` for the offline plan. Stop on incompatibility or pending review.
2. Run `python -IB /path/to/connector/cloud.py register --wif` from the app. A successful registration includes one owner-approved short provider request. Never read the owner's window. Missing WIF pins mean the release is unavailable. Do not add, download, replace or copy pins from the simulator.
3. Run `python -IB /path/to/connector/cloud.py check --wif`. Check verifies the binding without a second paid request. Report status only. On any failure stop, never retry a paid action or fall back to another provider. Never send secrets to a model.

## OpenAI organization setup

Use the [OpenAI WIF guide](https://developers.openai.com/api/docs/guides/workload-identity-federation). Register the exact issuer, audience and public JWKS displayed in the local window using uploaded JWKS. Map the exact subject to a dedicated project service account with permission for model requests. Enter only the identity provider ID and service account ID locally. Complete Authenticator pairing within 10 minutes. Remove trust in OpenAI when retiring a binding. Issued tokens can remain valid until expiry.

The default admission estimates reserve up to $0.01 per request, $5 per 24 hours and $30 per 30 days. Provider billing is authoritative. The current price schedule needs review by 1 February 2027 or calls will stop. Use the same CLI with `check --wif`, `rotate --wif`, `renew --wif`, `daily-on --wif`, `daily-off --wif` or `revoke --wif`. For other models and providers see [customer keys](INTEGRATIONS.md).

## Настройка владельца

Для одноразовой проверки в отдельной тестовой копии укажите агенту команду `cloud.py register --wif --max-calls 1`. Регистрация израсходует единственный вызов этой привязки. Проверка `cloud.py check --wif` доступна и после него. Повторная регистрация создаёт новую привязку со своим лимитом. Не повторяйте её после таймаута. Для обычного подключения флаг не нужен.

Для WIF отключите запись ключей TLS и переопределение системного доверия через SSLKEYLOGFILE, SSL_CERT_FILE и SSL_CERT_DIR. Если корпоративная среда требует такие настройки, остановите подключение до проверки администратором.

Откройте настройки безопасности организации OpenAI и создайте отдельный OIDC Workload Identity Provider. Скопируйте из локального окна Issuer, Audience и **только публичный JWKS** в режим uploaded JWKS. Создайте отдельную служебную учётную запись в нужном проекте, задайте точное сопоставление `sub`, без масок. Выберите только разрешение отправки запросов к модели. Ограничьте модель и расходы у провайдера.

Введите Identity Provider ID и Service Account ID в локальное окно. Не вводите API-ключ. Сканируйте QR-код в Authenticator и подтвердите короткий запрос. Временная регистрация истекает через 10 минут. При повторном создании привязки изменятся идентификатор и JWKS. Удалите старое доверие в OpenAI.

Для управления из каталога приложения используйте тот же cloud.py с флагом --wif. Команды rotate, renew, daily-on, daily-off и budget требуют нового одноразового кода. При смене сопоставления через rotate настройте доступ нового аккаунта у того же издателя и отключите прежнее сопоставление в OpenAI. Для смены подписывающего ключа требуется новая регистрация. Лимиты задаются вместе, например `budget --wif --day-cents 100 --month-cents 500 --request-micros 1000`. Экстренная команда `revoke --wif` отключает привязку. Отключите также доверие в OpenAI. Уже выданный токен может жить до окончания срока.

[Порядок настройки OpenAI](https://developers.openai.com/api/docs/guides/workload-identity-federation) · [Протокол обмена](https://developers.openai.com/api/reference/workload-identity-federation)
