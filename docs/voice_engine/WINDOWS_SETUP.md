# Windows setup

Tested commands are written for **Windows 10/11 + PowerShell 5.1 or PowerShell 7**. The package is
pure Python and uses SQLite, so there is nothing else to install. (The build environment for this
package was Linux; these are the standard Windows steps — the first run on your machine is the
real check.)

## 1. Install Python

1. Download Python **3.12** (3.11 also works) from <https://www.python.org/downloads/windows/>.
2. In the installer tick **"Add python.exe to PATH"**, then "Install Now".
3. Open a new PowerShell window and check:

```powershell
py --version          # Python 3.12.x
```

## 2. Get the project and create a virtual environment

```powershell
cd C:\path\to\dukaanos-voice-agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run the activation script:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

(Alternatively skip activation and call `.\.venv\Scripts\python.exe` directly in every command.)

## 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

`tzdata` is in `requirements.txt` because Windows has no system time-zone database; `zoneinfo`
needs it for `Asia/Kolkata`.

## 4. Configure `.env`

```powershell
Copy-Item .env.example .env
notepad .env
```

Set at least:

```dotenv
SARVAM_API_KEY=your_key_here
```

Save as UTF-8 (Notepad's default). The app reads `.env` from the folder you start it in, so run all
commands from the project root. Already-set environment variables win over `.env`.

Temporary override without editing the file:

```powershell
$env:SARVAM_API_KEY = "your_key_here"
```

## 5. Run the tests (no key needed)

```powershell
python -m pytest -q
# 100 passed
```

## 6. Run the API

```powershell
python run.py
```

Expected log: `Uvicorn running on http://127.0.0.1:8001`. Leave this window open. Open
<http://127.0.0.1:8001/docs> for the interactive API docs, or check health in a second PowerShell:

```powershell
curl.exe http://127.0.0.1:8001/api/v1/health
```

> In Windows PowerShell 5.1, `curl` is an alias for `Invoke-WebRequest`. Use **`curl.exe`** (as
> shown) or `Invoke-RestMethod`.

Stop the server with `Ctrl+C`.

## 7. Call it from PowerShell

### Text turn (JSON)

```powershell
$body = @{
  shop_id = "shop_123"
  text    = "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।"
  speak   = $false
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/v1/text/turn `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```

If Bengali/Hindi text looks garbled in the console, run `chcp 65001` first, or save the JSON body
in a UTF-8 file and send it with `curl.exe --data-binary "@body.json"`.

### Confirm

```powershell
$confirm = @{
  shop_id         = "shop_123"
  conversation_id = "<conversation_id from the previous response>"
  confirmation_id = "<confirmation.id>"
  decision        = "confirm"
  speak           = $false
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/v1/confirm `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($confirm))
```

### Voice turn (multipart audio)

```powershell
curl.exe -s -X POST http://127.0.0.1:8001/api/v1/voice/turn `
  -F "shop_id=shop_123" `
  -F "speak=true" `
  -F "audio=@C:\path\to\clip.m4a"
```

Save the returned `reply_audio_base64` to a file to listen to it:

```powershell
$r = curl.exe -s -X POST http://127.0.0.1:8001/api/v1/voice/turn -F "shop_id=shop_123" -F "audio=@clip.m4a" | ConvertFrom-Json
[IO.File]::WriteAllBytes("reply.mp3", [Convert]::FromBase64String($r.reply_audio_base64))
Invoke-Item reply.mp3
```

## 8. Useful commands

| Task | Command |
|---|---|
| Run all tests | `python -m pytest -q` |
| Run only the 16 scenarios | `python -m pytest tests/test_pipeline_scenarios.py -q` |
| Offline demo (no key) | `python scripts/demo_offline.py` |
| Live Sarvam smoke test (key) | `python scripts/smoke_sarvam.py` |
| Regenerate tool docs | `python scripts/export_tool_spec.py` |
| Run on another port | `$env:PORT = "8010"; python run.py` |
| Auto-reload while editing | `$env:DUKAANOS_RELOAD = "true"; python run.py` |
| Inspect the database | `python -c "import sqlite3; c=sqlite3.connect('data/dukaan_os.db'); print(c.execute('select count(*) from sales').fetchone())"` |

## 9. Common issues

| Symptom | Fix |
|---|---|
| `Activate.ps1 cannot be loaded because running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `.\.venv\Scripts\python.exe -m pytest` |
| `python` opens the Microsoft Store / not found | Use `py -3.12` or reinstall Python with "Add python.exe to PATH" |
| `ModuleNotFoundError: fastapi` | The venv is not active, or `pip install -r requirements-dev.txt` was run in another interpreter |
| `ZoneInfoNotFoundError: Asia/Kolkata` | `pip install tzdata` (already in `requirements.txt`) |
| `[Errno 10048] address already in use` | Another process is on 8001: `$env:PORT="8010"; python run.py` or stop the old process |
| `curl : The term 'curl' is not recognized` / odd output | Use `curl.exe`, not `curl` |
| Bengali/Hindi text shows as `???` in the console | `chcp 65001`; the API and database are unaffected (they are UTF-8) |
| `.env` values ignored | A real environment variable with the same name exists and wins; remove it or change it |
| `pip` SSL/proxy errors | Configure your proxy for pip (`pip config set global.proxy http://user:pass@host:port`) or use your organisation's index |
| `SARVAM_NOT_CONFIGURED` in a turn response | `SARVAM_API_KEY` is empty in the `.env` the server is reading; restart the server after editing |
| 403 `invalid_api_key_error` from Sarvam | Wrong/revoked key in `.env` |
| `data\dukaan_os.db` not created | The folder is created on first start; check you are running from the project root or set an absolute `DUKAANOS_DB_PATH` (forward slashes are fine) |
| Audio reply is silent | Check `reply_audio_base64` is not null and `warnings` has no `TTS_FAILED`; check `SARVAM_TTS_SPEAKER` is valid for `SARVAM_TTS_MODEL` |

## 10. Files created at runtime

- `data\dukaan_os.db` (plus `-wal` and `-shm` files while the server runs) — shop records,
  conversations, idempotency keys, turn cache. Back up the `.db` file (stop the server first or use
  SQLite's backup API) to back up everything.
- No audio files are written by the service; audio is returned as base64 in the JSON response.
