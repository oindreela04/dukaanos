# Integration contract — Antigravity FastAPI application

This document is the exact contract between the **DukaanOS Voice Intelligence Engine** (this
package) and the **Antigravity** React + FastAPI application. It lists the endpoints, request and
response schemas, environment variables, persistence rules and run instructions. Field names and
status values here match `app/schemas.py` and the tests.

---

## 1. What you are integrating

The engine is a self-contained FastAPI router (`app/api.py`) plus a `VoiceAgent`
(`app/core/pipeline.py`). It owns:

- speech-to-text, intent extraction, validation, confirmation, tool execution, reply and TTS;
- a reference SQLite business backend (`app/backend/sqlite_backend.py`) you can use as-is or replace;
- conversation state and idempotency records (SQLite by default).

It does **not** own authentication, shop onboarding, product UI or billing. The caller (Antigravity)
supplies an authenticated `shop_id` and renders the returned text and audio.

## 2. Two ways to integrate

### Option A — include the router in the Antigravity FastAPI app (recommended)

```python
# antigravity/main.py
from app.api import router as voice_router   # this package's app/api.py

app.include_router(voice_router)             # endpoints become /api/v1/...
```

`get_agent()` in `app/api.py` creates a `VoiceAgent` lazily on first use if `app.state.voice_agent`
is not set. To control construction (for example to use Antigravity's database), build it yourself:

```python
from app.bootstrap import build_agent
from app.config import Settings
from app.core.context import ConversationStore
from app.backend.db import Database

settings = Settings.from_env()

@app.on_event("startup")          # or in your lifespan
async def _start_voice():
    store_db = Database(settings.db_path)      # conversations + turn cache (small)
    store_db.init_schema()
    app.state.voice_agent = build_agent(
        settings,
        backend=my_antigravity_backend,          # optional: your DB adapter (section 11)
        store=ConversationStore(store_db),       # optional
    )
```

Notes:
- Mount the router at the root (`/api/v1/...`). If you must prefix it, include it with a prefix and
  tell the React client the new base path; the paths inside this document assume no extra prefix.
- The router has no auth dependency. Protect it with Antigravity's existing auth middleware or a
  dependency on the parent router. Never trust a `shop_id` that the browser chose without checking
  that the logged-in user owns that shop.
- If you use the module-level `app.main:app` instead, the same endpoints exist standalone.

### Option B — run this package as a separate service

```bash
python run.py                     # http://127.0.0.1:8001
```

Antigravity calls it server-side (recommended, keeps the Sarvam key off the browser) or from the
React app through your own proxy. In that case CORS only matters if the browser calls port 8001
directly; set `DUKAANOS_CORS_ORIGINS` to the React dev/prod origins.

## 3. Endpoints

Base path: `/api/v1`. All responses are JSON (UTF-8). Timestamps are ISO-8601 UTC.

| Method | Path | Body | Purpose |
|---|---|---|---|
| `POST` | `/voice/turn` | `multipart/form-data` | One voice turn: audio file, optional text fallback |
| `POST` | `/text/turn` | `application/json` | One text turn |
| `POST` | `/confirm` | `application/json` | Confirm or cancel a pending action (UI buttons) |
| `GET` | `/conversations/{conversation_id}` | — | Conversation snapshot for debugging / UI restore |
| `DELETE` | `/conversations/{conversation_id}` | — | Forget a conversation (pending action, draft, history, turn cache) |
| `GET` | `/tools` | — | The 17 tool definitions (schemas, rules, errors) |
| `GET` | `/health` | — | Liveness + configured models |
| `GET` | `/docs`, `/openapi.json` | — | FastAPI-generated OpenAPI (standalone app) |

### 3.1 `POST /api/v1/voice/turn`

`Content-Type: multipart/form-data`

| Field | Type | Required | Description |
|---|---|---|---|
| `shop_id` | text | yes | Authenticated shop identifier (1–64 chars) |
| `audio` | file | one of audio/text | Clip of at most **30 seconds** (webm, wav, mp3, m4a, ogg, flac, ...) |
| `text` | text | one of audio/text | Text fallback; if audio is also sent, audio wins for the transcript |
| `conversation_id` | text | no | Omit on the first turn; reuse the id returned in every response |
| `request_id` | text | no | Client-generated id for this HTTP attempt; reused for safe retries |
| `language_hint` | text | no | `bn-IN`, `hi-IN` or `en-IN`; useful for romanised text input |
| `shop_name` | text | no | Shown to the model as context; stored on first use |
| `speak` | bool | no (default `true`) | `false` skips Bulbul TTS and returns no audio |

Response: `TurnResponse` (section 4).

### 3.2 `POST /api/v1/text/turn`

```json
{
  "shop_id": "shop_123",
  "text": "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।",
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "request_id": "req_7c1e...",
  "language_hint": null,
  "speak": true,
  "shop_name": "Saha Kirana"
}
```

`shop_id` and `text` are required; everything else is optional. Extra fields are rejected with 422.

### 3.3 `POST /api/v1/confirm`

```json
{
  "shop_id": "shop_123",
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "confirmation_id": "cfm_3f2a1b4c5d6e7f80",
  "decision": "confirm",
  "speak": true
}
```

`decision` is `"confirm"` or `"cancel"`. Response: `TurnResponse`. Confirming the same id twice is
safe: the second call returns the stored result with `tool.duplicate: true`.

### 3.4 `GET /api/v1/conversations/{conversation_id}`

Returns the snapshot: `conversation_id`, `shop_id`, `language`, `turn_counter`, `pending`
(`id`, `intent`, `tool`, `arguments`, `expires_at` or `null`), `draft` (`intent`, `missing`,
`attempts` or `null`), `turns[]` (last 12, each `role`, `text`, `ts`, `language`, `intent`,
`status`) and `updated_at`. `404` when unknown.

### 3.5 `GET /api/v1/tools`

```json
{ "count": 17, "tools": [ { "name": "add_sale", "intent": "add_sale", "purpose": "...",
  "input_schema": { "...": "..." }, "required_fields": ["total_amount", "payment_received"],
  "optional_fields": ["customer_name", "..."], "validation_rules": ["..."], "returns": "...",
  "errors": ["INVALID_ARGUMENTS", "..."], "requires_confirmation": true, "read_only": false } ] }
```

### 3.6 `GET /api/v1/health`

```json
{ "status": "ok", "version": "1.0.0", "sarvam_configured": true,
  "models": { "stt": "saaras:v4", "llm": "sarvam-105b", "tts": "bulbul:v3" }, "timezone": "Asia/Kolkata" }
```

`status` is `"ok"` even when `sarvam_configured` is `false` (the process is alive but every turn will
fail with `SARVAM_NOT_CONFIGURED`). Use `sarvam_configured` as your readiness gate.

## 4. `TurnResponse` — the only response shape

| Field | Type | Notes |
|---|---|---|
| `conversation_id` | string | Always present; store it and send it on the next turn |
| `turn_id` | string | Unique per turn (also on cached replays it is the original id) |
| `shop_id` | string | Echo of the request |
| `status` | enum | `completed` · `needs_confirmation` · `needs_clarification` · `cancelled` · `failed` · `unsupported_language` |
| `transcript` | string | STT transcript, or the text that was sent |
| `input_mode` | `audio` \| `text` | Which input produced the turn |
| `detected_language` | string \| null | Language detected from STT / script (may be unsupported, e.g. `ta-IN`) |
| `language_source` | string \| null | `stt` · `script` · `hint` · `previous` · `default` · `confirmation` |
| `response_language` | string | Language of `reply_text` and `reply_audio_base64` (`bn-IN`, `hi-IN`, `en-IN`) |
| `intent` | string \| null | One of the 20 intents (or `null` when no intent was reached) |
| `confidence` | number \| null | Extraction confidence 0–1 |
| `missing_fields` | string[] | Field names the shopkeeper still needs to give, e.g. `["payment_received"]`; `[]` when nothing is missing |
| `clarification_code` | string \| null | Machine code for the question asked, e.g. `MISSING_PAYMENT_INFO` |
| `requires_confirmation` | bool | `true` only when `status == "needs_confirmation"` |
| `confirmation` | object \| null | `{ "id": "cfm_...", "intent": "add_sale", "expires_at": "<ISO UTC>" }` |
| `reply_text` | string | What to show / speak; always in `response_language` |
| `reply_audio_base64` | string \| null | Bulbul audio, base64; `null` when `speak=false`, TTS disabled or TTS failed |
| `reply_audio_mime` | string \| null | `audio/mpeg` for the default `mp3` codec |
| `tool` | object \| null | `{ "name", "ok", "duplicate", "data", "error" }` — present when a tool ran (or failed preflight) |
| `duplicate_request` | bool | `true` when this HTTP turn was answered from the request-id cache |
| `warnings` | string[] | e.g. `TTS_FAILED`, `TTS_NOT_CONFIGURED` |
| `error` | object \| null | `{ "code", "message", "retryable" }` for a failed turn |
| `timings_ms` | object | `stt_ms`, `llm_ms`, `preflight_ms`, `tool_ms`, `tts_ms`, `total_ms` |

### Status semantics (what the React app should do)

| `status` | Meaning | UI action |
|---|---|---|
| `completed` | Reply is final; if `tool.ok` a record was saved or a value was read | Show/speak `reply_text`; append to transcript |
| `needs_confirmation` | Nothing was written; `confirmation.id` is pending | Show confirm/cancel buttons (or let the user say "হ্যাঁ"/"हाँ"/"yes"/"না") and send `/confirm` or the next voice turn |
| `needs_clarification` | The agent asked a question; the partial request is kept as a draft | Show/speak the question; the next turn can just answer it |
| `cancelled` | Pending action dropped; nothing saved | Show/speak `reply_text` |
| `failed` | No record was written; `error.code` explains | Show/speak `reply_text`; offer retry when `error.retryable` |
| `unsupported_language` | Input was not Bengali/Hindi/English; reply is in English | Show `reply_text` |

### Example — Bengali sale, confirmation required

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "turn_id": "turn_0a1b2c3d4e5f6071",
  "shop_id": "shop_123",
  "status": "needs_confirmation",
  "transcript": "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
  "input_mode": "audio",
  "detected_language": "bn-IN",
  "language_source": "stt",
  "response_language": "bn-IN",
  "intent": "add_sale",
  "confidence": 0.98,
  "missing_fields": [],
  "clarification_code": null,
  "requires_confirmation": true,
  "confirmation": {
    "id": "cfm_3f2a1b4c5d6e7f80",
    "intent": "add_sale",
    "expires_at": "2026-12-24T16:45:00+00:00"
  },
  "reply_text": "নতুন কাস্টমার Rahul যোগ হবে। Rahul নামে ৫০০ টাকার বিক্রি হবে। ২০০ টাকা পেয়েছেন। ৩০০ টাকা বাকি থাকবে। এই লেনদেনটি সংরক্ষণ করব?",
  "reply_audio_base64": "SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4Ljc2LjEwMAAAAAAAAAAAAAAA...",
  "reply_audio_mime": "audio/mpeg",
  "tool": null,
  "duplicate_request": false,
  "warnings": [],
  "error": null,
  "timings_ms": { "stt_ms": 640.2, "llm_ms": 880.5, "preflight_ms": 2.1, "tts_ms": 410.7, "total_ms": 1940.0 }
}
```

### Example — after `POST /api/v1/confirm`

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "turn_id": "turn_6b7c8d9e0f1a2b3c",
  "shop_id": "shop_123",
  "status": "completed",
  "transcript": "",
  "input_mode": "text",
  "detected_language": "bn-IN",
  "language_source": "confirmation",
  "response_language": "bn-IN",
  "intent": "add_sale",
  "confidence": null,
  "missing_fields": [],
  "clarification_code": null,
  "requires_confirmation": false,
  "confirmation": null,
  "reply_text": "নতুন কাস্টমার Rahul যোগ হয়েছে। লেনদেনটি সংরক্ষণ হয়েছে। Rahul এর কাছে ৩০০ টাকা বাকি।",
  "reply_audio_base64": "SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4Ljc2LjEwMAAAAAAAAAAAAAAA...",
  "reply_audio_mime": "audio/mpeg",
  "tool": {
    "name": "add_sale",
    "ok": true,
    "duplicate": false,
    "data": {
      "sale_id": "sale_5a6b7c8d9e0f",
      "customer_name": "Rahul",
      "customer_created": true,
      "total_amount": "500.00",
      "payment_received": "200.00",
      "amount_due": "300.00",
      "customer_balance_after": "300.00",
      "business_date": "2026-12-24",
      "items_count": 0,
      "stock_updated": [],
      "unmatched_items": []
    },
    "error": null
  },
  "duplicate_request": false,
  "warnings": [],
  "error": null,
  "timings_ms": { "tool_ms": 4.8, "tts_ms": 402.1, "total_ms": 430.0 }
}
```

## 5. Confirmation flow

```
turn 1  -> status needs_confirmation, confirmation.id = cfm_X        (nothing written)
turn 2a -> user says "হ্যাঁ" / "हाँ" / "yes" / "ঠিক আছে" ...          (voice or text turn)
turn 2b -> POST /confirm { confirmation_id: cfm_X, decision: confirm } (UI button)
        -> tool runs with idempotency_key = cfm_X
        -> status completed, tool.ok = true, tool.data = backend result
turn 2c -> "না" / "no" / "cancel" or POST /confirm decision=cancel
        -> status cancelled, nothing written
```

Rules enforced by the pipeline:

- A pending action lives for `DUKAANOS_CONFIRMATION_TTL_SECONDS` (default 600 s). After that it is
  ignored; a confirmation attempt returns `needs_clarification` with the "expired" message.
- Only one pending action exists per conversation. A different request (not a yes/no) drops it.
- Yes/no words are recognised in all three languages and in romanised forms (`haan`, `nahi`, ...),
  independent of the pending action's original language. The confirmation reply is composed in the
  language of the confirming turn.
- The confirmation id is the idempotency key. The backend checks and stores it in the same
  transaction as the write. Repeating the same confirm (button double-click, network retry, or
  saying "হ্যাঁ" twice) returns the stored result with `tool.duplicate: true`.
- A failed execution clears the pending action; the reply says nothing was saved. The user repeats
  the request.

## 6. Idempotency and replay

| Mechanism | Key | Effect |
|---|---|---|
| HTTP turn replay | `request_id` + `conversation_id` | A repeat returns the exact cached `TurnResponse` (same `turn_id`, audio included) with `duplicate_request: true`; Sarvam is not called again |
| Transaction idempotency | `confirmation_id` | A repeated confirmation returns the stored tool result with `tool.duplicate: true`; no second row is written |
| Duplicate-sale warning | conversation + customer + total + paid + within `DUKAANOS_DUPLICATE_WINDOW_SECONDS` | The agent asks "An identical transaction was saved a few minutes ago. Shall I record this one again anyway?" before creating a second, identical sale |

Use `request_id` for every retried HTTP call (timeout, flaky mobile network, user double-tap). The
React client should generate a new `request_id` per user action, not per HTTP attempt.

## 7. HTTP errors (transport level)

Turn-level failures are **not** HTTP errors: they are `200` with `status: "failed"` and `error`.
HTTP errors are only for malformed requests:

| Status | `detail.code` | When |
|---|---|---|
| 404 | `CONVERSATION_NOT_FOUND` | `/confirm` or `/conversations/{id}` with an unknown id |
| 409 | `CONVERSATION_SHOP_MISMATCH` | `conversation_id` belongs to another `shop_id` |
| 413 | `AUDIO_TOO_LARGE` | Audio exceeds `DUKAANOS_MAX_AUDIO_BYTES` (default 25 MB) |
| 422 | `EMPTY_AUDIO` / `EMPTY_INPUT` / Pydantic validation | Empty audio file, no audio and no text, or invalid JSON body |
| 500 | `INTERNAL_ERROR` | Unexpected server error (logged with traceback) |

Body shape: `{ "detail": { "code": "...", "message": "..." } }`.

Turn-level `error.code` values: `STT_FAILED`, `STT_EMPTY`, `LLM_FAILED`, `LLM_INVALID_OUTPUT`,
`SARVAM_NOT_CONFIGURED`, `UNSUPPORTED_LANGUAGE`, `EMPTY_INPUT`, `CUSTOMER_NOT_FOUND`,
`PRODUCT_NOT_FOUND`, `INSUFFICIENT_STOCK`, `CUSTOMER_EXISTS`, `PRODUCT_EXISTS`, `INVALID_ARGUMENTS`,
`BACKEND_ERROR`. Full table: `docs/ERROR_HANDLING.md`.

## 8. Environment variables

Copy `.env.example` to `.env`. The app reads `.env` from the current working directory and never
overrides variables already set in the environment.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SARVAM_API_KEY` | **yes** | — | Sarvam API key (`api-subscription-key` header) |
| `SARVAM_BASE_URL` | no | `https://api.sarvam.ai` | Sarvam API base URL |
| `SARVAM_TIMEOUT_SECONDS` | no | `20` | Per-request timeout |
| `SARVAM_MAX_RETRIES` | no | `2` | Retries for 429/5xx/network/timeout |
| `SARVAM_STT_MODEL` | no | `saaras:v4` | Speech-to-text model |
| `SARVAM_STT_MODE` | no | `transcribe` | `transcribe`, `codemix`, `translit`, `translate`, `verbatim` |
| `SARVAM_STT_LANGUAGE_CODE` | no | `unknown` | `unknown` = auto-detect |
| `SARVAM_LLM_MODEL` | no | `sarvam-105b` | `sarvam-105b` or `sarvam-105b-conversations` |
| `SARVAM_LLM_REASONING_EFFORT` | no | `low` | `low`, `high`, `max`, or empty to omit; ignored by `*-conversations` |
| `SARVAM_LLM_TEMPERATURE` | no | `0.1` | Extraction temperature |
| `SARVAM_LLM_MAX_TOKENS` | no | `1200` | Extraction output cap |
| `DUKAANOS_TTS_ENABLED` | no | `true` | `false` disables TTS entirely |
| `SARVAM_TTS_MODEL` | no | `bulbul:v3` | TTS model |
| `SARVAM_TTS_SPEAKER` | no | `shubh` | Speaker id valid for the chosen TTS model |
| `SARVAM_TTS_PACE` | no | `1.0` | 0.5–2.0 |
| `SARVAM_TTS_OUTPUT_CODEC` | no | `mp3` | `mp3`, `wav`, ... |
| `SARVAM_TTS_SAMPLE_RATE` | no | `22050` | Output sample rate |
| `DUKAANOS_DB_PATH` | no | `./data/dukaan_os.db` | SQLite file for the reference backend, conversations, turn cache |
| `DUKAANOS_TIMEZONE` | no | `Asia/Kolkata` | "Today" and business dates |
| `DUKAANOS_CONFIRMATION_TTL_SECONDS` | no | `600` | Pending confirmation lifetime |
| `DUKAANOS_DRAFT_TTL_SECONDS` | no | `600` | Partial-request draft lifetime |
| `DUKAANOS_MAX_CLARIFY_ATTEMPTS` | no | `3` | Clarifications before restarting the request |
| `DUKAANOS_CONTEXT_MAX_TURNS` | no | `12` | Turns kept per conversation |
| `DUKAANOS_DUPLICATE_WINDOW_SECONDS` | no | `600` | Window for the identical-sale warning |
| `DUKAANOS_MIN_CONFIDENCE` | no | `0.5` | Below this, the agent asks the user to repeat |
| `DUKAANOS_MAX_AUDIO_BYTES` | no | `26214400` | Upload size cap |
| `DUKAANOS_CORS_ORIGINS` | no | `*` | Comma-separated origins for the standalone app |
| `HOST`, `PORT`, `DUKAANOS_RELOAD` | no | `127.0.0.1`, `8001`, `false` | `run.py` only |

## 9. Persistence

The default `DUKAANOS_DB_PATH` SQLite file holds:

- `shops`, `customers`, `products`, `sales`, `sale_items`, `payments`, `expenses`,
  `inventory_movements` — business records (reference backend);
- `tool_executions` — idempotency keys → stored tool result;
- `conversations` — one JSON document per conversation (language, turns, pending, draft);
- `turn_requests` — `(conversation_id, request_id)` → cached `TurnResponse`.

Money is stored as TEXT with two decimals (`"500.00"`), never as REAL. Back up the single file to
back up everything.

## 10. Frontend (React) contract

1. Record with `MediaRecorder`; stop at 30 seconds. Send `audio` as a `Blob` with a filename
   (`turn.webm`). Formats accepted by Sarvam STT: webm, wav, mp3, m4a, ogg, opus, flac, aac, amr.
2. Generate a `request_id` per user action; reuse it if the HTTP call is retried.
3. Keep `conversation_id` from the response and send it on the next turn.
4. If `reply_audio_base64` is present, play it:
   `new Audio("data:" + reply_audio_mime + ";base64," + reply_audio_base64).play()`.
   Otherwise show `reply_text` (and use `speechSynthesis` as a last-resort fallback if you want).
5. On `needs_confirmation`, render `reply_text` plus Confirm / Cancel buttons that call
   `POST /api/v1/confirm` with `confirmation.id`. If the user just speaks again, the voice turn
   handles "হ্যাঁ"/"না" without any button.
6. On `failed`, show `reply_text`; if `error.retryable` is true, show a retry button that resends
   the same `request_id` (and `conversation_id`).

A ready client is in `examples/react_voice_client.ts`.

## 11. Using Antigravity's database instead of the reference backend

Implement this duck-typed adapter and pass it to `build_agent(settings, backend=adapter)`:

```python
class BackendAdapter:
    def ensure_shop(self, shop_id: str, name: str | None = None) -> None: ...
    def get_shop_name(self, shop_id: str) -> str: ...
    def preflight(self, tool_name: str, shop_id: str, args: dict, *, context: dict | None = None) -> dict: ...
    def execute_tool(self, tool_name: str, shop_id: str, args: dict, *,
                     idempotency_key: str | None = None, context: dict | None = None) -> dict: ...
    def get_tool_execution(self, idempotency_key: str) -> dict | None: ...
```

- `args` are already validated and JSON-normalised by the executor: decimals are strings
  (`"500.00"`), dates are `YYYY-MM-DD` strings, `None` for absent optionals.
- `execute_tool` returns `{"data": <dict per docs/TOOL_SPEC.md>, "duplicate": <bool>}`. It must
  check `idempotency_key` and store the result **in the same transaction as the write**.
- `preflight` returns the preview data the confirmation message needs (for `add_sale`:
  `customer_exists`, `new_customer`, `duplicate`; for `record_payment`: `customer_name`,
  `balance_before`, `balance_after`; for `update_inventory`: `product_name`, `unit`,
  `previous_qty`, `new_qty`; otherwise `{}`).
- Raise `app.core.errors.DomainError(code, message, details=...)` for business-rule failures. The
  pipeline turns `CUSTOMER_NOT_FOUND`, `PRODUCT_NOT_FOUND`, `INSUFFICIENT_STOCK`,
  `CUSTOMER_EXISTS`, `PRODUCT_EXISTS` and `CUSTOMER_REQUIRED` into the right spoken messages.
- `context` is `{"conversation_id": "..."}`; use it for the duplicate-sale check if you want it.

Conversation state and the turn cache stay in this package's SQLite file unless you pass your own
`ConversationStore`.

## 12. Run instructions

### Linux / macOS

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set SARVAM_API_KEY
python run.py                   # http://127.0.0.1:8001
# or: uvicorn app.main:app --host 0.0.0.0 --port 8001
```

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env     # then edit .env and set SARVAM_API_KEY
python run.py
```

Full Windows notes, including execution-policy and `curl.exe` examples: `docs/WINDOWS_SETUP.md`.

### Verify

```bash
curl http://127.0.0.1:8001/api/v1/health
curl -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"shop_123","text":"আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।","speak":false}'
```

## 13. Acceptance checklist for the integration

- [ ] `GET /api/v1/health` returns `status: "ok"` and `sarvam_configured: true`.
- [ ] A Bengali sale returns `needs_confirmation`, then `completed` after confirm, and the sale is
      visible in your database with `total_amount 500.00`, `payment_received 200.00`.
- [ ] Repeating the confirm call does not create a second sale (`tool.duplicate: true`).
- [ ] `GET /api/v1/conversations/{id}` shows the pending action before confirm and `null` after.
- [ ] A Hindi inventory question returns the quantity stored in your database.
- [ ] An English expense returns `needs_confirmation` and saves only after confirm.
- [ ] Saying "রাহুলের কাছে কত বাকি?" returns the balance your backend calculates (not 0, not a guess).
- [ ] A Tamil (or other unsupported) request returns `status: "unsupported_language"` with an English reply.
- [ ] With `SARVAM_API_KEY` removed, a turn returns `status: "failed"`, `error.code: "SARVAM_NOT_CONFIGURED"`,
      and nothing is written.
- [ ] The React client plays `reply_audio_base64` and renders Confirm/Cancel on `needs_confirmation`.
