# Prepare one Python file offline

Start in the GateByKey checkout with Python 3.12+ and PowerShell.
Use a temporary directory outside the checkout. The file below is source
for the migration tool to inspect. **Do not run the sample app.** You
do not need an SDK, account, API key or running VDS.

## Create a disposable project

```powershell
$app = Join-Path ([IO.Path]::GetTempPath()) ("sample project " + [guid]::NewGuid())
New-Item -ItemType Directory -Path $app | Out-Null
@'
from openai import OpenAI
client = OpenAI()
def ask(text):
    return client.chat.completions.create(model="sample", messages=[{"role":"user","content":text}]).choices[0].message.content
'@ | Set-Content -LiteralPath "$app/app.py" -Encoding ascii
```

## Preview the change

```powershell
$hash = (Get-FileHash "$app/app.py").Hash
python -B integrate.py --project "$app"
(Get-FileHash "$app/app.py").Hash -eq $hash
Get-ChildItem -Force $app -Name
```

Look for `supported`, one file and one call. The hash comparison should
print `True` and the listing should contain only `app.py`. Stop if the
tool reports `review_required`.

## Apply and inspect

```powershell
python -B integrate.py --project "$app" --apply
Get-Content "$app/app.py"
Get-ChildItem "$app/gatebykey_runtime" -Name
```

Expect `prepared`. The import changes from `from openai import OpenAI`
to `from gatebykey_runtime import OpenAI`. The generated
`gatebykey_runtime/` folder contains the adapter, bridge, license and
activation instructions. The chat call stays in the source file.

## Verify offline

```powershell
python -B integrate.py --project "$app" --check
```

Check for `"state": "verified"`, `"offline_check": "passed"`,
`"live": false` and `"credentials_changed": false`. This checks the
prepared source and bundled adapter locally. It does not activate
the app or contact a provider.
