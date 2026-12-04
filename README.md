# Desktop Buddy

Desktop Buddy is a local-first Electron chat companion backed by FastAPI and a local Ollama model.

## Setup

### Backend

```powershell
cd C:\desktop-buddy\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
$env:BUDDY_TOKEN = "replace-with-at-least-16-characters"
.\.venv\Scripts\python.exe main.py
```

The backend binds only to `127.0.0.1`.

### Desktop

```powershell
cd C:\desktop-buddy\desktop
npm install
npm run electron:dev
```

## Tests

```powershell
cd C:\desktop-buddy\backend
$env:BUDDY_TOKEN = "test-token-1234567890"
.\.venv\Scripts\python.exe -m pytest -q
```

Real Windows integration tests are opt-in:

```powershell
$env:RUN_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q tests/test_integration.py
Remove-Item Env:RUN_INTEGRATION
```

## Eval

```powershell
cd C:\desktop-buddy\backend
.\.venv\Scripts\python.exe -m evals.tool_calling_eval qwen3.5:2b qwen3.5:4b
```

Results are written to `backend/evals/results/`.
