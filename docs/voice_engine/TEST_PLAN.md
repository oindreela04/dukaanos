# Test plan

## 1. Test layers

| Layer | File(s) | What it proves | Needs a key? |
|---|---|---|---|
| L1 Unit | `tests/test_money_language.py`, `tests/test_schema_and_extractor.py`, `tests/test_sarvam_client.py` | Decimal money, Indian grouping, native digits, script detection, yes/no lexicons, strict JSON schema, extractor retry, exact Sarvam request paths/headers/bodies, retry and error mapping | no (`httpx.MockTransport`) |
| L2 Tools | `tests/test_tools.py` | All 17 tools: validation, happy path, domain errors, stock effects, reports, atomicity, idempotency, duplicate preflight, fuzzy lookup | no |
| L3 Pipeline | `tests/test_pipeline_scenarios.py` | The full 11-stage turn with a scripted Sarvam double and the real SQLite backend: confirmations, clarifications, drafts, language switching, failures, TTS failure, expiry, replay | no |
| L4 HTTP | `tests/test_api.py` | FastAPI endpoints: multipart audio, JSON text, confirm, conversations, tools, health, 404/409/413/422 | no |
| L5 Live smoke | `scripts/smoke_sarvam.py` + curl steps below | Real Saaras, Sarvam 105B and Bulbul calls with your key | **yes** |
| L6 Manual voice | shopkeeper-style recordings | Accent, noise, code-mixing, real latency | **yes** |

Run everything that needs no key:

```bash
python -m pytest -q                                   # 100 passed, ~1 s
python -m pytest tests/test_pipeline_scenarios.py -q  # the 16 scenarios
python scripts/demo_offline.py                        # readable conversation transcript
```

## 2. Required scenario matrix (brief §11)

In the pipeline tests, clarification codes (e.g. `MISSING_PAYMENT_INFO`) are asserted through
`TurnResponse.clarification_code`; `TurnResponse.missing_fields` carries the field name
(`["payment_received"]`).

| # | Scenario | Test(s) | Expected result |
|---|---|---|---|
| 1 | Bengali sale recording | `test_bengali_partial_sale_requires_confirmation_then_saves` | `needs_confirmation` with ৫০০ / ২০০ / ৩০০ and a confirmation id; no row before yes; after "হ্যাঁ" `completed`, one sale (500.00 / 200.00), balance 300.00 |
| 2 | Hindi sale recording | `test_hindi_full_payment_sale` | Hindi confirmation; "हाँ" → `completed`; `amount_due 0.00`, balance 0.00 |
| 3 | English expense recording | `test_english_expense_recording` | "Record 250 rupees as electricity expense?" → "yes" → one expense row (250.00, electricity) |
| 4 | Bengali customer balance query | `test_bengali_balance_query_uses_backend_value` | Reply is exactly the backend balance ("Rahul এর কাছে ৩০০ টাকা বাকি।") |
| 5 | Hindi inventory query | `test_hindi_inventory_query` | "Chini का स्टॉक १२.५ किलो है।" from the stored stock |
| 6 | Partial payment | `test_partial_payment_then_repayment_reduces_balance`, `test_money_precision_in_sale_and_balance` | Balance = total − paid; a later payment reduces it (300 → 200); paise precision kept |
| 7 | Full payment | `test_full_payment_leaves_zero_balance`, `test_add_sale_without_items_and_walk_in` | Zero balance; walk-in sale allowed only when fully paid |
| 8 | Missing customer name | `test_missing_customer_name_is_asked_then_draft_completes` | `needs_clarification` "বাকি ৩০০ টাকা কার নামে লিখব?"; no sale; the next turn sends `PARTIAL_REQUEST` to the extractor |
| 9 | Missing payment information | `test_missing_payment_information_is_asked` | "Rahul কি পুরো ৫০০ টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?"; no pending, no sale |
| 10 | Ambiguous amount | `test_ambiguous_amount_is_asked` | `MISSING_TOTAL_AMOUNT` question; no sale |
| 11 | Unsupported language | `test_unsupported_language_text_is_declined_in_english`, `test_unsupported_language_from_stt_is_declined` | `status unsupported_language`, `detected_language ta-IN`, English reply, no LLM call |
| 12 | Speech recognition failure | `test_speech_recognition_failure_asks_to_repeat` | `failed`, `error.code STT_FAILED`, "could not hear that clearly", nothing written |
| 13 | Sarvam API failure | `test_llm_failure_does_not_execute_anything`, `test_invalid_llm_json_is_repaired_once`, `test_invalid_llm_json_twice_fails_cleanly` | `failed`, `LLM_FAILED` / `LLM_INVALID_OUTPUT`; one repair attempt; no pending, no write; plus `test_sarvam_client.py` for retry/backoff/4xx mapping |
| 14 | Duplicate request | `test_duplicate_request_id_replays_cached_turn`, `test_duplicate_confirmation_executes_only_once`, `test_repeated_identical_sale_gets_duplicate_warning` | Replay returns the same turn (`duplicate_request: true`) with one LLM call; second confirm writes nothing (`tool.duplicate: true`); repeated identical sale gets a warning before a second row |
| 15 | Language switching | `test_language_switching_preserves_shop_context`, `test_pending_confirmation_can_be_confirmed_in_another_language` | Same conversation/shop; Bengali sales answer then Hindi expense answer; history passed to the extractor; pending confirmed in Hindi replies in Hindi |
| 16 | Backend tool failure | `test_unknown_customer_payment_fails_before_confirmation`, `test_backend_crash_is_reported_and_nothing_is_saved`, `test_insufficient_stock_blocks_sale_before_confirmation` | `failed` with a specific code; "Nothing was saved"; no rows; no success wording |

### Additional behaviour covered

| Area | Test(s) |
|---|---|
| Example F full flow (ambiguous → partial answer → confirm) | `test_example_f_ambiguous_payment_then_complete` |
| Cancel via voice / via endpoint | `test_cancel_saves_nothing`, `test_confirm_endpoint_cancel` |
| Pending expiry | `test_expired_pending_is_not_executed` |
| TTS failure keeps text | `test_tts_failure_still_returns_text` |
| Audio turn uses STT transcript | `test_audio_turn_uses_stt_transcript` |
| Missing expense category | `test_missing_expense_category_is_asked` |
| Inventory update (add) with preview | `test_inventory_update_flow` |
| Draft re-asked on `clarify` | `test_clarify_intent_repeats_the_draft_question` |
| Help / unknown intent | `test_help_and_unknown_intent` |
| Overpayment → advance | `test_overpayment_creates_advance` |
| Conversation cannot switch shop | `test_conversation_cannot_be_reused_for_another_shop`, `test_conversation_shop_mismatch_is_409` |
| 17 tools + registry + OpenAI tool defs | `test_tools.py` (registry tests) |
| HTTP validation / size / 404 / 409 | `test_api.py` |
| Retry matrix (429, 503, 400, 403, timeout, network) | `test_sarvam_client.py` |

## 3. Live smoke test (requires `SARVAM_API_KEY`)

These steps were **not** run in the build environment (no key). Run them once after configuring
`.env`.

### 3.1 Sarvam services directly

```bash
python scripts/smoke_sarvam.py
```

Expected:
- `LLM:` a short Bengali sentence (proves `/v2/chat/completions` + `sarvam-105b` + key).
- `TTS bytes:` a few KB, `audio/mpeg`, and `smoke_tts.mp3` written.
- `STT:` a transcript close to "নমস্কার", `language_code` `bn-IN` (proves `/speech-to-text`).

Common failures: 403 `invalid_api_key_error` → wrong/missing key; 402 → no credits; 400 → model or
speaker id changed (re-check `docs/SARVAM_SETUP.md`).

### 3.2 API: Bengali sale, confirm, verify

```bash
python run.py &        # Windows: start in a second terminal with: python run.py
curl -s http://127.0.0.1:8001/api/v1/health
```

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"smoke_shop","text":"আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।","speak":false}'
```

Expect `status: "needs_confirmation"`, `intent: "add_sale"`, `reply_text` containing ৫০০ / ২০০ / ৩০০
and a `confirmation.id`. Copy the `conversation_id` and `confirmation.id`:

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/confirm \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"smoke_shop","conversation_id":"<conv>","confirmation_id":"<cfm>","decision":"confirm","speak":false}'
```

Expect `status: "completed"`, `tool.ok: true`, `tool.data.customer_balance_after: "300.00"`,
`reply_text` with ৩০০. Repeat the same confirm → `tool.duplicate: true`, still one sale:

```bash
python - <<'PY'
import sqlite3
c = sqlite3.connect("data/dukaan_os.db")
print(c.execute("select count(*), total_amount, payment_received from sales").fetchall())
print(c.execute("select count(*) from tool_executions").fetchone())
PY
```

### 3.3 API: a real voice turn

Record 5–10 seconds in Bengali or Hindi (phone voice memo is fine, ≤ 30 s), then:

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/voice/turn \
  -F shop_id=smoke_shop -F speak=true -F audio=@clip.m4a
```

Expect `transcript` in the spoken language, `status` `completed` or `needs_confirmation`, and
`reply_audio_base64` that plays as `audio/mpeg`. Then ask the follow-ups from Example E (Bengali
sales, then Hindi expenses) with the same `conversation_id` and check the reply language switches.

### 3.4 Live checks worth doing

- [ ] All three languages produce natural-sounding audio in the right voice.
- [ ] A noisy shop recording still yields a usable transcript (or `STT_EMPTY` + a polite retry prompt).
- [ ] Numbers read aloud match the reply text (৫০০, ३००, 500).
- [ ] `timings_ms.total_ms` on a normal connection (record it; see targets below).
- [ ] An invalid key produces `failed` + `SARVAM_NOT_CONFIGURED`, not a 500.

## 4. Acceptance criteria

A build is acceptable when:

1. `python -m pytest -q` passes with zero failures.
2. All 16 required scenarios have a passing test with the expected status, reply language, DB row
   count and computed balance shown in the matrix above.
3. A confirmation never writes before "yes", and repeating it never writes twice.
4. No reply claims a save when `tool.ok` is false; failure replies say nothing was saved.
5. The balance/stock/total in every reply equals the value in the database for the same shop.
6. Language switching keeps the same conversation/shop and answers in the newest language.
7. Live smoke test (§3) passes for STT, LLM and TTS with a real key.

## 5. Performance targets (to measure live, not claimed here)

| Stage | Target (p50) | Notes |
|---|---|---|
| STT (5–10 s clip) | < 1.5 s | depends on clip length and network |
| Intent extraction | < 2.5 s | `reasoning_effort=low`; `sarvam-105b-conversations` may be faster |
| Preflight + tool | < 50 ms | local SQLite |
| TTS (one short sentence) | < 1.5 s | |
| Total turn | < 5 s p50, < 8 s p95 | measure from `timings_ms` |

If extraction latency dominates, try `SARVAM_LLM_MODEL=sarvam-105b-conversations` and compare
accuracy on the same scenarios.

## 6. Manual / exploratory tests

| Test | Input | Expected |
|---|---|---|
| Code-mixed Bengali-English | "Rahul কে 500 টাকার goods দিয়েছি, 200 cash দিয়েছে" | `add_sale`, bn-IN reply |
| Code-mixed Hindi-English | "Rahul ko 2 kg Chini 80 rupaye mein becha" | `add_sale` with item Chini 2 kg |
| Spoken number words | "দুই হাজার পাঁচশো টাকা বিক্রি" | `total_amount "2500"` |
| Romanised Hindi | "Rahul ko 500 ka maal becha, 200 diya" with `language_hint=hi-IN` | hi-IN reply |
| Tamil / Telugu audio | any request | English "I can understand…" |
| Interruption | pending sale → "আজকের বিক্রি কত?" | pending dropped; sales answer given |
| "না" after confirmation | pending sale → "না" | `cancelled`, no row |
| Double tap on Confirm | two `/confirm` calls | one row, second `tool.duplicate: true` |
| Unknown product | "চিনির স্টক কত?" with no Chini product | "কোনো পণ্য স্টকে নেই" + suggestion if close |
| Long audio (45 s) | upload | 400 from Sarvam → `STT_FAILED` (or pre-trim in the client) |

## 7. Regression checklist after any change

- [ ] `python -m pytest -q`
- [ ] `python scripts/export_tool_spec.py` if a tool schema changed (docs regenerated)
- [ ] `python scripts/demo_offline.py` still shows Example A / C / F correctly
- [ ] `.env.example` lists any new variable and `INTEGRATION_CONTRACT.md` §8 is updated
- [ ] `app/prompts/*.md` still matches the extraction schema field names (the schema test checks the
      intent list, not every field description)
- [ ] The live smoke test (§3) after a model-id or prompt change
