# Error handling and retry strategy

## 1. Principles

1. **A failed action never looks like a success.** The reply for any failure says that nothing was
   saved and what to do next. Only `ToolResult.ok == True` unlocks a "saved" sentence.
2. **Retry only what is safe.** Transient Sarvam failures (429, 5xx, timeout, network) are retried
   in the client. Validation errors, auth errors and business-rule failures are not.
3. **Writes are idempotent, so a retry cannot duplicate money.** A retried confirmation reuses the
   confirmation id as the idempotency key; the backend returns the stored result.
4. **The shopkeeper's language is kept in failures.** Error replies are composed in the turn's
   language (or the conversation's last language when no transcript exists).
5. **TTS failure is not a turn failure.** The text reply is still returned.

## 2. Error taxonomy

`retryable` tells the React client whether to offer a retry button. `error.code` is machine-readable;
`reply_text` is what the shopkeeper hears.

| Code | Layer | Retryable | What happened | Spoken reply (bn / hi / en, abbreviated) |
|---|---|---|---|---|
| `SARVAM_NOT_CONFIGURED` | config | no | `SARVAM_API_KEY` missing | "এই মুহূর্তে আমি বুঝতে পারছি না…" / "अभी समझ नहीं पा रहा…" / "I cannot process that right now…" |
| `STT_FAILED` | STT | yes (if upstream said so) | Sarvam STT failed after retries | "আপনার কথা ঠিকমতো শোনা যায়নি। একটু জোরে, আবার বলবেন?" / "आपकी बात ठीक से सुनाई नहीं दी…" / "I could not hear that clearly. Please say it again." |
| `STT_EMPTY` | STT | yes | transcript empty (silence / noise) | same as `STT_FAILED` |
| `LLM_FAILED` | LLM | yes (if upstream said so) | chat completion failed after retries | "দুঃখিত, এই মুহূর্তে আমি বুঝতে পারছি না…" / "माफ़ कीजिए, अभी समझ नहीं पा रहा…" / "Sorry, I cannot process that right now…" |
| `LLM_INVALID_OUTPUT` | LLM | yes | model returned non-JSON twice | same as `LLM_FAILED` |
| `UNSUPPORTED_LANGUAGE` | language | no | detected language not bn/hi/en | English: "I can understand Bengali, Hindi and English…" |
| `EMPTY_INPUT` | API | no | no audio and no text | generic unknown reply (HTTP 422 happens earlier) |
| `INVALID_ARGUMENTS` | tool validation | no | arguments failed Pydantic rules | "তথ্যগুলো ঠিকমতো মেলেনি। আবার বলবেন?" / "जानकारी ठीक से मेल नहीं खाई…" / "Some details did not match…" |
| `CUSTOMER_NOT_FOUND` | backend | no | no customer matches (with suggestions) | "Rahul নামে কোনো কাস্টমার খুঁজে পাইনি। নামটা আবার বলবেন? আপনি কি Rahim বলতে চেয়েছেন?" |
| `PRODUCT_NOT_FOUND` | backend | no | no product matches (with suggestions) | "Chini নামে কোনো পণ্য স্টকে নেই। আগে পণ্যটি যোগ করতে হবে।" |
| `INSUFFICIENT_STOCK` | backend | no | stock would go negative | "Chini এর স্টকে মাত্র ৫ কেজি আছে। ১০ কেজি দেওয়া যাবে না।" |
| `CUSTOMER_EXISTS` | backend | no | adding a duplicate customer | "Rahul আগে থেকেই কাস্টমারের তালিকায় আছে।" |
| `PRODUCT_EXISTS` | backend | no | adding a duplicate product | "Chini আগে থেকেই পণ্যের তালিকায় আছে।" |
| `CUSTOMER_REQUIRED` | backend | no | credit sale with no customer | "বাকি টাকা কার নামে লিখব? কাস্টমারের নাম বলুন।" |
| `BACKEND_ERROR` | backend | yes | unexpected exception; transaction rolled back | "দুঃখিত, কিছু একটা সমস্যা হয়েছে। কিছুই সংরক্ষণ হয়নি। আবার চেষ্টা করবেন?" / "माफ़ कीजिए, कुछ गड़बड़ हो गई। कुछ भी सेव नहीं हुआ…" / "Sorry, something went wrong. Nothing was saved. Please try again." |
| `TTS_FAILED` | TTS | n/a (warning) | Bulbul failed; text is still returned | warning in `warnings[]`, `reply_audio_base64: null` |
| `TTS_NOT_CONFIGURED` | TTS | n/a (warning) | key missing; text is still returned | warning in `warnings[]` |

The pipeline returns HTTP `200` with `status: "failed"` for all of the above (except
`unsupported_language`, which has its own status). HTTP 4xx/5xx is reserved for malformed requests
and conversation ownership errors — see `INTEGRATION_CONTRACT.md` §7.

## 3. Retry matrix

| Call | Where retried | Trigger | Attempts | Backoff | After the last attempt |
|---|---|---|---|---|---|
| Sarvam STT | `SarvamClient._request` | 408/409/425/429/5xx, timeout, transport error | 1 + `SARVAM_MAX_RETRIES` (default 3 total) | `min(8, 0.5·2^n) + jitter`; `Retry-After` honoured, capped 10 s | `SarvamError` → `STT_FAILED` |
| Sarvam chat (extraction) | same | same | same | same | `SarvamError` → `LLM_FAILED` |
| Extraction JSON repair | `IntentExtractor.extract` | reply is not valid JSON / fails Pydantic | 1 extra call with a repair message | none | `LLMInvalidOutput` → `LLM_INVALID_OUTPUT` |
| Sarvam TTS | `SarvamClient._request` | same | same | same | warning `TTS_FAILED`, text reply kept |
| Backend tool | `SqliteBackend.execute_tool` | SQLite "locked"/"busy" only | 2 attempts, 100 ms apart | fixed 100 ms | exception → `BACKEND_ERROR` |
| Backend business error | none | `DomainError` | 1 | — | `failed` reply |
| HTTP turn | client | network timeout / 5xx | client decides | — | resend with the **same** `request_id` → cached response (`duplicate_request: true`) |
| Confirmation | client | double click / timeout | client decides | — | resend the same `confirmation_id` → `tool.duplicate: true` |

## 4. What is never retried

- 400, 401, 403, 402, 422 from Sarvam (bad request, auth, quota, unprocessable text).
- A failed business rule (`CUSTOMER_NOT_FOUND`, `INSUFFICIENT_STOCK`, `INVALID_ARGUMENTS`, ...).
- A write that returned `ok: false` is not silently re-executed. The shopkeeper repeats the request
  (a new confirmation id is created), or the client re-sends the same confirmation id, which can
  only return the stored result.
- Audio larger than the limit or longer than 30 seconds — send a shorter clip.

## 5. Duplicate protection

| Scenario | Protection |
|---|---|
| Client retries the same HTTP turn | `(conversation_id, request_id)` cache returns the original `TurnResponse` with `duplicate_request: true`; no second LLM call |
| Confirm button pressed twice / "হ্যাঁ" said twice | `tool_executions` row with the same `confirmation_id` → stored result, `tool.duplicate: true`, no second write |
| Same sale spoken again within 10 minutes in the same conversation | Preflight `duplicate: true` → agent asks "An identical transaction was saved a few minutes ago. Shall I record this one again anyway?"; only an explicit yes creates the second sale |
| Crash between write and response | The write and the idempotency row share one transaction, so either both exist or neither does |

## 6. Failure behaviour by stage

| Stage fails | Transcript kept? | Pending action | Draft | What the user sees |
|---|---|---|---|---|
| STT | no | unchanged (a new turn supersedes only after a transcript exists) | unchanged | "could not hear that clearly", `error.code = STT_FAILED` |
| Language unsupported | yes | unchanged | unchanged | English explanation, `status = unsupported_language` |
| LLM | yes | cleared | cleared | "cannot process that right now" |
| Validation (missing field) | yes | none | saved for the next turn | a short question, `status = needs_clarification` |
| Preflight | yes | none | cleared | specific message (unknown customer, low stock, duplicate) |
| Tool execution | yes | cleared | cleared | "nothing was saved" + reason; `tool.ok = false` |
| TTS | yes | unchanged | unchanged | full text reply, `warnings = ["TTS_FAILED"]` |

## 7. Logging and observability

- `dukaanos` / module loggers record unexpected backend exceptions with traceback
  (`logger.exception`) and TTS/JSON warnings with the exception message. Amounts and transcripts are
  not logged by the pipeline.
- Every `TurnResponse` carries `timings_ms` (`stt_ms`, `llm_ms`, `preflight_ms`, `tool_ms`, `tts_ms`,
  `total_ms`) and `warnings[]` for dashboards.
- `SarvamError` carries `status_code`, `request_id` (Sarvam's), `code`, `retryable` — include the
  Sarvam `request_id` when contacting Sarvam support.
- `GET /api/v1/health` exposes `sarvam_configured` and the configured model ids.

## 8. Operator checklist when something fails

1. `GET /api/v1/health` → is `sarvam_configured` true and are the model ids right?
2. Look at `error.code` and `error.message` in the turn response.
3. 401/403 → fix `SARVAM_API_KEY`. 402 → add credits. 400/422 → check the configured model/speaker.
4. `BACKEND_ERROR` → check the server log for the traceback; the transaction rolled back.
5. `STT_FAILED` on good audio → check clip length (≤ 30 s) and format; check Sarvam status.
6. If TTS warnings appear but the text is right, the shopkeeper can still read the reply; fix the
   TTS model/speaker configuration.
