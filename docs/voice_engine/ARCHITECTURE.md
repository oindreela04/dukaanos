# Architecture

## 1. Goal

Let a kirana shopkeeper run the shop by speaking naturally in Bengali, Hindi, English or a
code-mixed mix, while every number the agent says and every record it writes is confirmed by the
shop's database. The agent is an operator, not a chatbot: it selects a business tool, validates
arguments, asks for confirmation, executes once, and reports the backend's result.

Hard constraints the design follows:

- Never fabricate a customer, amount, product, stock level, balance or history.
- The backend calculates balances, totals and reports; the language model does not.
- Never claim an action succeeded unless the backend returned success.
- Confirm before writing; make confirmation idempotent; no destructive voice commands.
- Reply in the language of the latest request and keep context across language switches.

## 2. Pipeline

`app/core/pipeline.py` (`VoiceAgent`) runs the same stages for every turn.

| # | Stage | Code | What happens | On failure |
|---|---|---|---|---|
| 1 | Audio input | `api.py` | Multipart audio (≤ 30 s, ≤ 25 MB) or text | 413 / 422 HTTP |
| 2 | Speech to text | `SarvamClient.transcribe` | `saaras:v4`, auto language | `STT_FAILED` / `STT_EMPTY` → ask to repeat |
| 3 | Language detection | `core/language.py` | STT code → hint → Unicode script → previous → English; unsupported codes stop here | `unsupported_language` |
| 4 | Conversation context | `core/context.py` | Load state; prune expired pending/draft; resolve yes/no against a pending action | — |
| 5 | Intent classification + entity extraction | `core/intent_extractor.py` | One `sarvam-105b` call with strict `json_schema`; the partial draft and recent turns are included | `LLM_FAILED`, `LLM_INVALID_OUTPUT` |
| 6 | Validation | `core/validation.py` | Intent → validated tool arguments or a clarification code | `needs_clarification` + draft |
| 7 | Tool selection | `intent_schema.INTENT_TO_TOOL` | Deterministic mapping (the model never picks a tool) | — |
| 8 | Preflight (writes) | `backend.preflight` | Customer/product existence, stock, duplicate sale; builds the confirmation preview | `failed` before confirmation |
| 9 | Confirmation | `pipeline._process` / `_confirm_pending` | Pending action with id + TTL; execute only on yes / `/confirm` | `cancelled`, expired |
| 10 | Tool execution | `tools/executor.py` → `backend.execute_tool` | Pydantic validation, then one SQLite transaction with the idempotency key | `failed`, nothing written |
| 11 | Result verification | `ToolResult.ok` | The reply is chosen from `data` only when `ok` is true | `failed` message |
| 12 | Reply composition | `core/responses.py` | Deterministic templates in bn-IN / hi-IN / en-IN, native digits | — |
| 13 | Text to speech | `SarvamClient.text_to_speech` | `bulbul:v3`, same language code as the reply | warning `TTS_FAILED`, text still returned |

Timings for stages 2, 5, 8, 10 and 13 are returned in `timings_ms`.

## 3. Turn state machine

```
                    +--> unsupported_language (no LLM call)
                    |
input -> language --+--> pending? --yes--> execute pending --> completed | failed
                    |        |--no---> cancelled
                    |        |--other-> drop pending, continue
                    |
                    +--> extract --> help ----------------------> completed
                                   unknown_intent / low conf ---> needs_clarification
                                   clarify (with draft) --------> needs_clarification (same question)
                                   missing / invalid field -----> needs_clarification (draft saved)
                                   read tool -------------------> completed | failed
                                   write tool -> preflight fail -> failed
                                              -> preflight ok ---> needs_confirmation (pending saved)
```

Conversation state (`ConversationState`, JSON in `conversations.state_json`):

- `language` — last supported language (used for TTS of error replies and as a fallback).
- `turns[]` — last `DUKAANOS_CONTEXT_MAX_TURNS` user/assistant turns (text + language + intent + status).
- `pending` — one `PendingAction` (id, intent, tool, validated arguments, preview, expiry, duplicate flag).
- `draft` — one `Draft` (partial extraction fields, missing code, clarify data, attempts, expiry).
- `last_tool`, `turn_counter`, `updated_at`.

## 4. Data model (reference backend)

`app/backend/db.py` creates these tables. All money columns are TEXT decimal strings.

| Table | Key columns | Purpose |
|---|---|---|
| `shops` | `id`, `name` | One row per shop |
| `customers` | `id`, `shop_id`, `name`, `name_key` (unique per shop), `phone` | Customer directory |
| `products` | `id`, `shop_id`, `name`, `name_key`, `unit`, `sale_price`, `purchase_price`, `stock_qty`, `low_stock_threshold` | Stock items |
| `sales` | `id`, `shop_id`, `customer_id` (nullable), `total_amount`, `payment_received`, `payment_mode`, `conversation_id`, `business_date`, `created_at` | Sale header |
| `sale_items` | `id`, `sale_id`, `product_id` (nullable), `product_name`, `quantity`, `unit`, `unit_price`, `line_total` | Item lines (line_total nullable when the shopkeeper only gave a lump sum) |
| `payments` | `id`, `shop_id`, `customer_id`, `amount`, `business_date` | Repayments against udhaar |
| `expenses` | `id`, `shop_id`, `category`, `amount`, `note`, `business_date` | Shop expenses |
| `inventory_movements` | `id`, `product_id`, `delta`, `reason`, `ref_id` | Audit trail of stock changes |
| `tool_executions` | `idempotency_key` (PK), `tool_name`, `data_json` | Exactly-once record per confirmed action |
| `conversations` | `id`, `shop_id`, `state_json` | Conversation state |
| `turn_requests` | `(conversation_id, request_id)`, `response_json` | HTTP turn replay cache |

Derived values (never stored): customer balance = Σ(sale total − sale payment_received) − Σ(payments);
outstanding total = Σ positive balances; report totals = sums over `business_date` ranges in
`Asia/Kolkata`; estimated profit = (sales − uncosted sales) − COGS (quantity × product purchase_price)
− expenses.

Customer and product lookup: exact match on a normalised key (`casefold`, strip non-word characters),
then `difflib` close match at cutoff 0.84. Misses raise `CUSTOMER_NOT_FOUND` / `PRODUCT_NOT_FOUND`
with up to three suggestions.

## 5. Write path (example: `add_sale`)

```
Shopkeeper: "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।"
  extractor -> {intent: add_sale, customer_name: Rahul, total_amount: "500",
                payment_received: "200", payment_status: "partial"}
  validation -> {customer_name: Rahul, total_amount: "500.00", payment_received: "200.00",
                 items: [], business_date: null, create_customer_if_missing: true}
  preflight  -> customer_exists: false, new_customer: true, duplicate: false
  pending    -> cfm_xxx (TTL 600 s), state saved, reply: "নতুন কাস্টমার Rahul যোগ হবে। ... সংরক্ষণ করব?"
Shopkeeper: "হ্যাঁ"
  is_confirm -> execute(add_sale, args, idempotency_key="cfm_xxx")
  backend transaction:
      BEGIN IMMEDIATE
      SELECT tool_executions WHERE key = cfm_xxx   -- absent
      INSERT customer Rahul (name_key rahul)
      INSERT sale (500.00, 200.00, conversation_id)
      COMMIT with INSERT tool_executions(cfm_xxx, add_sale, data_json)
  reply from data: "নতুন কাস্টমার Rahul যোগ হয়েছে। লেনদেনটি সংরক্ষণ হয়েছে। Rahul এর কাছে ৩০০ টাকা বাকি।"
```

If the same `cfm_xxx` is executed again, the transaction finds the stored key and returns the stored
`data` with `duplicate: true`; nothing is inserted. If any step inside the transaction raises, the
transaction rolls back, no key is stored, and the reply says nothing was saved.

## 6. Structured extraction

- `app/core/intent_schema.py` holds the strict JSON schema (25 top-level fields, all required,
  `additionalProperties: false`, `anyOf` with `null` for optional values). It is sent as
  `response_format = {"type": "json_schema", "json_schema": {"name": "dukaan_intent", "strict": true, "schema": ...}}`.
- `app/prompts/intent_extraction.md` defines the rules: null over guesses, never assume full
  payment, Latin transliteration of names, number-word conversion, date resolution from the current
  date, expense categories, stock modes, how to merge a `PARTIAL_REQUEST`, and worked examples.
- The extractor validates the JSON with Pydantic; an invalid reply gets one repair turn, then
  `LLM_INVALID_OUTPUT` (turn fails cleanly, no tool runs).
- `ExtractedIntent` tolerates an unknown intent (→ `unknown_intent`) and clamps confidence.

## 7. Clarification codes

`core/validation.py` returns one of these; `core/responses.py` turns each into a short question in
the turn's language. The partial extraction is stored as a `Draft` so the next utterance is merged
by the extractor. `TurnResponse.missing_fields` reports the field name still needed (e.g.
`["payment_received"]`); `TurnResponse.clarification_code` carries the code below.

`MISSING_TOTAL_AMOUNT`, `MISSING_PAYMENT_INFO`, `MISSING_PAYMENT_AMOUNT`, `MISSING_CUSTOMER_NAME`,
`MISSING_CUSTOMER_NAME_FOR_PAYMENT`, `MISSING_CUSTOMER_NAME_FOR_BALANCE`, `MISSING_EXPENSE_AMOUNT`,
`MISSING_EXPENSE_CATEGORY`, `MISSING_PRODUCT_NAME`, `MISSING_QUANTITY`, `MISSING_STOCK_MODE`,
`MISSING_ITEM_QUANTITY`, `MISSING_CUSTOMER_FOR_ADD`, `MISSING_PRODUCT_FOR_ADD`, `INVALID_AMOUNT`,
`PAYMENT_EXCEEDS_TOTAL`, `ITEMS_TOTAL_MISMATCH`, `INVALID_DATE`, `GENERIC`.

After `DUKAANOS_MAX_CLARIFY_ATTEMPTS` (default 3) unanswered clarifications the draft is dropped and
the agent says "Let's start again."

## 8. Design decisions and trade-offs

**Why the model extracts instead of calling tools directly.** The brief needs a reliable system for
a noisy voice channel and real money. A strict intent schema over a fixed 20-intent catalogue is
easier to validate, cheaper to audit, and lets the pipeline enforce confirmation and idempotency
before any write. OpenAI-style function definitions for all 17 tools are still exported
(`app/tools/registry.py::openai_tools`, `docs/tool_schemas.json`) for teams that want a native
tool-calling variant; the executor and backend are unchanged in that mode.

**Why replies are templated rather than model-written.** Every sentence that contains a number is
built from backend data, so the model cannot paraphrase a balance or a stock figure. The templates
are short, polite and tested in all three languages. `agent_system.md` is the behavioural contract
and can be used if an LLM phrasing layer is added later (with the same numeric guardrails).

**Why names are Latin transliterations.** A shopkeeper may say "রাহুল" in Bengali and "Rahul" in
English in the same conversation. One canonical key (Latin) keeps the customer and product
consistent across languages and scripts. The reply mixes the Latin name into Bengali/Hindi speech,
which is how shopkeepers already speak ("Rahul এর কাছে ৩০০ টাকা বাকি").

**Why SQLite for the reference backend.** Zero setup, transactional, and easy to run on a shop
laptop. The adapter surface is two methods, so production can use Antigravity's database.

**Why the duplicate-sale warning.** Voice creates a real risk of the same sale being entered twice.
The preflight compares customer, total, payment and conversation within a 10-minute window and asks
before writing a second identical sale. Genuine repeat sales are still allowed after confirmation.

**Why no delete tool.** "Delete the last sale" is ambiguous and irreversible. The agent explains
that records can only be corrected from the account screen and offers a correcting entry instead.

## 9. Extension points

- **Backend adapter** — implement `execute_tool`, `preflight`, `get_tool_execution`, `ensure_shop`,
  `get_shop_name`; pass to `build_agent(settings, backend=...)`.
- **Conversation store** — replace `ConversationStore` with Redis using the same methods (`get`,
  `save`, `delete`, `get_cached_turn`, `cache_turn`).
- **Native tool calling** — use `openai_tools()` with `tool_choice="auto"` and route the model's
  `tool_calls` through `ToolExecutor`; keep confirmation for `WRITE_TOOLS`.
- **LLM phrasing layer** — optional; must only rephrase the composed reply and may not introduce
  numbers that are not in the tool result.
- **More languages** — add a code to `SUPPORTED_LANGUAGES`, templates in `responses.py`, and the
  matching TTS speaker. `saaras:v4` and `sarvam-105b` already cover more Indian languages.
- **Batch audio (> 30 s)** — not wired; the REST STT limit is 30 s.

## 10. Security and privacy

- The Sarvam key stays server-side. Never send it to the browser.
- Audio is forwarded to Sarvam for transcription and not stored by this package; the transcript is
  kept in conversation state (last 12 turns). Add retention rules if your deployment needs them.
- `shop_id` is trusted from the caller; put the router behind Antigravity's authentication and
  verify shop ownership. A conversation id cannot be reused for another shop (`409`).
- Logs contain tool names and error codes, not amounts or transcripts, except where a warning
  includes an exception message. Review logging before production.
- Prompt injection from speech is limited by design: the extraction model returns JSON only and
  cannot call tools; the worst case is a mis-extracted intent that still needs confirmation.
