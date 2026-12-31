# GateByKey prompts

[English](#en) · [Русский](#ru) · [Español](#es) · [All languages](docs/prompts/README.md) · [Setup guide](FREE.md)

## EN

**[Cloud Free with your own credentials](INTEGRATIONS.md)** · [OpenAI WIF](WIF.md)

```text
Connect this project's supported providers to GateByKey Cloud Free using https://github.com/anshin000/gatebykey-vds/blob/main/INTEGRATIONS.md. Identify providers from code without accessing secrets. Replace direct calls with signed Cloud calls and verify storage without paid requests or payments. I will enter credentials and codes in the local window. Never inspect the screen, clipboard, environment files or binding files.
```

**[Cloud Free simulator](CLOUD.md)** for a disposable project without a VDS. Simulator only. Confirm in the local window.

```text
Connect this disposable Python project to GateByKey Cloud Free using https://github.com/anshin000/gatebykey-vds/blob/main/CLOUD.md. Simulator only. Register the project, wait for me to confirm in the local window and verify the connection. Never read credentials or request keys or codes.
```

### Free on your VDS

Open the Python app directory in Claude Code or Codex. Copy one block into the chat. Replace `my-vds` with your verified SSH alias where shown. Never paste an API key in the prompt.

For installation, use a stopped development checkout and review [the requirements](FREE.md#before-the-agent-runs). GateByKey Free supports Python text chat with one fixed OpenAI model. Registration is automatic. You cover the VDS and model usage.

### Key on your VDS

The owner must first place the OpenAI API key in a private file at `~/.gatebykey/import/openai.key` on the VDS. No model call is made.

```text
Connect this Python project to GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Follow CLAUDE.md and FREE.md. Use my verified SSH alias my-vds.
The OpenAI key is on the VDS. Register the app, install the connector,
update the code and check connectivity. Make no model calls.
Never open or print secrets.
```

### Move a key from .env

**One potentially billable OpenAI call.** Use a private, untracked `.env`. The CLI transfers the key directly over SSH. Existing backups and other copies remain unchanged.

```text
Connect this Python project to GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Follow CLAUDE.md and FREE.md. Use my verified SSH alias my-vds.
I authorize free.py to move OPENAI_API_KEY from .env directly to my VDS
over SSH and make one short billable OpenAI call. Remove the entry only
after success. Never open .env yourself or print secrets.
Run free.py check and report the result. Do not retry the model call.
```

### App and connector on the same VDS

Use only if you accept that the application user can read the connector’s files. Separate OS accounts provide stronger isolation.

```text
Connect this Python project to GateByKey Free on this VDS.
https://github.com/anshin000/gatebykey-vds
Follow CLAUDE.md and FREE.md. Install the connector under the current
user with --here. The OpenAI key is already in the VDS import file.
Register, update the code and check connectivity without SSH or model calls.
Never open or print secrets.
```

### Check compatibility offline

Requires Git and Python 3.12+. Only the repository download needs network access. The plan checks code compatibility without connecting to a VDS or provider.

```text
Check whether this Python project supports GateByKey.
https://github.com/anshin000/gatebykey-vds
Follow CLAUDE.md. Clone outside the project and run only the offline plan
with integrate.py --project . Report compatibility and call counts.
Do not apply changes, register, access secrets, use SSH or call a model.
```

### Check an existing connection

Use the original app directory and OS account. The check verifies the signed node response and relay connection. It does not test the provider key.

```text
Check this project's existing GateByKey Free connection.
https://github.com/anshin000/gatebykey-vds
Follow CLAUDE.md and FREE.md. Clone outside the project. Run only
free.py check from the app directory using its Python environment.
Report the status without opening secrets. Do not register, reinstall,
edit the project, revoke access or call a model.
```

## RU

**[Cloud Free с вашими ключами](INTEGRATIONS.md)** · [OpenAI WIF](WIF.md)

```text
Подключи нужные этому проекту интеграции через GateByKey Cloud Free по https://github.com/anshin000/gatebykey-vds/blob/main/INTEGRATIONS.md. Найди провайдеров по коду без доступа к секретам. Замени прямые вызовы на подписанные вызовы Cloud и проверь хранение без платных запросов и платежей. Я сам введу ключи и коды в локальном окне. Не читай экран, буфер обмена, .env и файлы привязки.
```

**[Имитатор Cloud Free](CLOUD.md)** для тестовой копии проекта. Только имитатор. Подтвердите подключение в локальном окне.

```text
Подключи GateByKey Cloud Free к этой тестовой копии Python-проекта по https://github.com/anshin000/gatebykey-vds/blob/main/CLOUD.md. Только имитатор. Зарегистрируй проект, дождись моего подтверждения в локальном окне и проверь подключение. Не читай секреты и не запрашивай ключи или коды.
```

### Free на своём VDS

Откройте каталог Python-проекта в Claude Code или Codex. Скопируйте один блок в чат. Если в нём есть `my-vds`, замените его на свой проверенный SSH-алиас. Никогда не вставляйте API-ключ в промпт.

Для установки используйте копию проекта для разработки. Остановите приложение и проверьте [требования](FREE.md#before-the-agent-runs). GateByKey Free поддерживает текстовый чат с одной фиксированной моделью OpenAI. Регистрация автоматическая. Вы оплачиваете свой VDS и использование модели.

### Ключ уже на VDS

Владелец заранее сохраняет ключ OpenAI в `~/.gatebykey/import/openai.key` на VDS. Подключение проходит без вызова модели.

```text
Подключи этот Python-проект к GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Следуй CLAUDE.md и FREE.md. Используй мой SSH-алиас my-vds.
Ключ OpenAI уже на VDS. Зарегистрируй проект, установи коннектор,
обнови код и проверь связь без вызова модели.
Не открывай и не выводи секреты.
```

### Перенос ключа из .env

**Один тестовый запрос к OpenAI может быть платным.** Файл `.env` должен быть доступен только владельцу и исключён из Git. Клиент передаст ключ напрямую по SSH. Резервные копии останутся без изменений.

```text
Подключи этот Python-проект к GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Следуй CLAUDE.md и FREE.md. Используй мой SSH-алиас my-vds.
Разрешаю free.py перенести OPENAI_API_KEY из .env напрямую на мой VDS
по SSH и сделать один короткий платный запрос к OpenAI. Удали строку
только после успешной проверки. Сам не открывай .env и не выводи секреты.
Выполни free.py check, сообщи результат. Не повторяй запрос к модели.
```

### Приложение и коннектор на одном VDS

При установке под одной учётной записью приложение сможет читать файлы коннектора. Для разделения доступа используйте разных пользователей ОС.

```text
Подключи этот Python-проект к GateByKey Free на текущем VDS.
https://github.com/anshin000/gatebykey-vds
Следуй CLAUDE.md и FREE.md. Установи коннектор от текущего пользователя
через --here. Ключ OpenAI уже в файле импорта на VDS.
Зарегистрируй проект, обнови код и проверь связь без SSH и вызова модели.
Не открывай и не выводи секреты.
```

### Проверка совместимости офлайн

Нужны Git и Python 3.12+. Сеть нужна только для загрузки репозитория. Проверяется совместимость кода. Доступ к VDS и провайдеру не требуется.

```text
Проверь, подходит ли этот Python-проект для GateByKey.
https://github.com/anshin000/gatebykey-vds
Следуй CLAUDE.md. Клонируй репозиторий вне проекта и выполни только
офлайн-проверку integrate.py --project . Сообщи результат и число вызовов.
Не меняй проект, не регистрируй его, не читай секреты, не используй SSH
и не вызывай модель.
```

### Проверка действующего подключения

Запустите под тем же пользователем ОС в исходном каталоге проекта. Проверяются подпись узла и связь с GateByKey. Ключ провайдера при этом не проверяется.

```text
Проверь действующее подключение GateByKey Free в этом проекте.
https://github.com/anshin000/gatebykey-vds
Следуй CLAUDE.md и FREE.md. Клонируй репозиторий вне проекта.
В каталоге проекта и его окружении выполни только free.py check.
Сообщи статус без чтения секретов. Не регистрируй проект заново,
не переустанавливай коннектор, не меняй код, не отзывай доступ
и не вызывай модель.
```

## ES

Abre el directorio de la aplicación de Python en Claude Code o Codex. Copia un solo bloque en el chat. Donde aparezca `my-vds`, sustitúyelo por tu alias SSH verificado. Nunca pegues una clave de API en el mensaje.

Antes de instalar, revisa los requisitos y detén la aplicación en tu copia de desarrollo. GateByKey Free admite chat de texto en Python con un único modelo fijo de OpenAI. El registro es automático. Tú pagas el VDS y el uso del modelo.

### Clave en tu VDS

El propietario debe guardar primero la clave de API de OpenAI en el archivo privado `~/.gatebykey/import/openai.key` del VDS. No se llama al modelo.

```text
Conecta este proyecto de Python a GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Sigue CLAUDE.md y FREE.md. Usa mi alias SSH verificado my-vds.
La clave de OpenAI está en el VDS. Registra la aplicación, instala el
conector, actualiza el código y comprueba la conexión. No llames al modelo.
Nunca abras ni muestres secretos.
```

### Trasladar una clave desde .env

Una única llamada a OpenAI puede generar un cargo. Usa un archivo `.env` privado y fuera del control de versiones. La CLI transfiere la clave directamente por SSH. Las copias de seguridad y las demás copias existentes no cambian.

```text
Conecta este proyecto de Python a GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Sigue CLAUDE.md y FREE.md. Usa mi alias SSH verificado my-vds.
Autorizo a free.py a trasladar OPENAI_API_KEY desde .env directamente a
mi VDS por SSH y a realizar una única llamada breve de pago a OpenAI.
Elimina la entrada solo si la llamada tiene éxito. Nunca abras .env por
tu cuenta ni muestres secretos. Ejecuta free.py check e informa del
resultado. No vuelvas a intentar la llamada al modelo.
```

### Aplicación y conector en el mismo VDS

Usa esta opción solo si aceptas que el usuario de la aplicación pueda leer los archivos del conector. Las cuentas de sistema separadas ofrecen mayor aislamiento.

```text
Conecta este proyecto de Python a GateByKey Free en este VDS.
https://github.com/anshin000/gatebykey-vds
Sigue CLAUDE.md y FREE.md. Instala el conector con el usuario actual
mediante --here. La clave de OpenAI ya está en el archivo de importación
del VDS. Registra la aplicación, actualiza el código y comprueba la
conexión sin usar SSH ni llamar al modelo. Nunca abras ni muestres secretos.
```

### Comprobar la compatibilidad sin conexión

Se necesitan Git y Python 3.12+. Solo la descarga del repositorio necesita acceso a la red. El plan comprueba la compatibilidad del código sin conectarse a un VDS ni a un proveedor.

```text
Comprueba si este proyecto de Python es compatible con GateByKey.
https://github.com/anshin000/gatebykey-vds
Sigue CLAUDE.md. Clona el repositorio fuera del proyecto y ejecuta solo
el plan sin conexión con integrate.py --project . Informa sobre la
compatibilidad y el número de llamadas. No apliques cambios, no registres
la aplicación, no accedas a secretos, no uses SSH ni llames al modelo.
```

### Comprobar una conexión existente

Usa el directorio y la cuenta del sistema operativo originales de la aplicación. La comprobación verifica la respuesta firmada del nodo y la conexión con el servidor intermediario. No valida la clave del proveedor.

```text
Comprueba la conexión existente de este proyecto a GateByKey Free.
https://github.com/anshin000/gatebykey-vds
Sigue CLAUDE.md y FREE.md. Clona el repositorio fuera del proyecto.
Desde el directorio de la aplicación, ejecuta únicamente free.py check
con el entorno de Python de la aplicación. Informa del estado sin abrir
secretos. No registres ni reinstales nada, no modifiques el proyecto,
no revoques el acceso ni llames al modelo.
```
