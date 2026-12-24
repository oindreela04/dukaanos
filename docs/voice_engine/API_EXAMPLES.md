# API examples

All examples assume the service is running at `http://127.0.0.1:8001` (change the host/port if you
mounted the router elsewhere). Audio strings are shortened with `...`.

## 0. Health and tool list

```bash
curl -s http://127.0.0.1:8001/api/v1/health
```

```json
{
  "status": "ok",
  "version": "1.0.0",
  "sarvam_configured": true,
  "models": { "stt": "saaras:v4", "llm": "sarvam-105b", "tts": "bulbul:v3" },
  "timezone": "Asia/Kolkata"
}
```

```bash
curl -s http://127.0.0.1:8001/api/v1/tools | python -m json.tool | head -40
```

Returns `{"count": 17, "tools": [...]}`; each tool has `name`, `intent`, `purpose`, `input_schema`,
`required_fields`, `optional_fields`, `validation_rules`, `returns`, `errors`,
`requires_confirmation`, `read_only`. A static copy is in `docs/tool_schemas.json`.

## 1. Text turn — Bengali sale with partial payment

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{
    "shop_id": "shop_123",
    "text": "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
    "speak": true
  }'
```

Response (audio shortened):

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "turn_id": "turn_0a1b2c3d4e5f6071",
  "shop_id": "shop_123",
  "status": "needs_confirmation",
  "transcript": "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।",
  "input_mode": "text",
  "detected_language": "bn-IN",
  "language_source": "script",
  "response_language": "bn-IN",
  "intent": "add_sale",
  "confidence": 0.98,
  "missing_fields": [],
  "requires_confirmation": true,
  "confirmation": { "id": "cfm_3f2a1b4c5d6e7f80", "intent": "add_sale", "expires_at": "2026-12-24T16:45:00+00:00" },
  "reply_text": "নতুন কাস্টমার Rahul যোগ হবে। Rahul নামে ৫০০ টাকার বিক্রি হবে। ২০০ টাকা পেয়েছেন। ৩০০ টাকা বাকি থাকবে। এই লেনদেনটি সংরক্ষণ করব?",
  "reply_audio_base64": "SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4...",
  "reply_audio_mime": "audio/mpeg",
  "tool": null,
  "duplicate_request": false,
  "warnings": [],
  "error": null,
  "timings_ms": { "llm_ms": 880.5, "preflight_ms": 2.1, "tts_ms": 410.7, "total_ms": 1298.0 }
}
```

Nothing is written yet. The next step is a confirmation — by voice, text or the confirm endpoint.

## 2. Confirm (button)

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/confirm \
  -H "Content-Type: application/json" \
  -d '{
    "shop_id": "shop_123",
    "conversation_id": "conv_9f1c2d3e4a5b6c7d",
    "confirmation_id": "cfm_3f2a1b4c5d6e7f80",
    "decision": "confirm",
    "speak": false
  }'
```

Response (audio omitted because `speak` is false):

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
  "requires_confirmation": false,
  "confirmation": null,
  "reply_text": "নতুন কাস্টমার Rahul যোগ হয়েছে। লেনদেনটি সংরক্ষণ হয়েছে। Rahul এর কাছে ৩০০ টাকা বাকি।",
  "reply_audio_base64": null,
  "reply_audio_mime": null,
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
  "timings_ms": { "tool_ms": 4.8, "total_ms": 12.0 }
}
```

The same confirmation can be given by voice instead: `POST /api/v1/text/turn` (or `/voice/turn`)
with `{"shop_id":"shop_123","conversation_id":"conv_9f1c...","text":"হ্যাঁ"}`.

Confirming again with the same `confirmation_id` returns `"duplicate": true` and writes nothing.

## 3. Voice turn (multipart)

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/voice/turn \
  -F "shop_id=shop_123" \
  -F "conversation_id=conv_9f1c2d3e4a5b6c7d" \
  -F "speak=true" \
  -F "audio=@clip.webm"
```

Response (fields trimmed):

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "turn_id": "turn_1c2d3e4f5a6b7c8d",
  "shop_id": "shop_123",
  "status": "completed",
  "transcript": "রাহুলের কাছে কত টাকা বাকি?",
  "input_mode": "audio",
  "detected_language": "bn-IN",
  "language_source": "stt",
  "response_language": "bn-IN",
  "intent": "get_customer_balance",
  "confidence": 0.97,
  "reply_text": "Rahul এর কাছে ৩০০ টাকা বাকি।",
  "reply_audio_base64": "SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4...",
  "reply_audio_mime": "audio/mpeg",
  "tool": {
    "name": "get_customer_balance",
    "ok": true,
    "duplicate": false,
    "data": { "customer_name": "Rahul", "balance": "300.00", "advance_amount": "0.00" },
    "error": null
  },
  "timings_ms": { "stt_ms": 640.2, "llm_ms": 840.0, "tool_ms": 1.9, "tts_ms": 402.1, "total_ms": 1885.0 }
}
```

## 4. Hindi inventory query (text)

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"shop_123","conversation_id":"conv_9f1c2d3e4a5b6c7d","text":"चीनी का स्टॉक कितना बचा है?","speak":false}'
```

```json
{
  "status": "completed",
  "response_language": "hi-IN",
  "intent": "check_inventory",
  "reply_text": "Chini का स्टॉक १२.५ किलो है।",
  "tool": {
    "name": "check_inventory",
    "ok": true,
    "data": {
      "product": { "product_id": "prod_ab12cd34ef56", "product_name": "Chini", "quantity": "12.5", "unit": "kg",
                   "sale_price": "40.00", "purchase_price": "30.00", "low_stock_threshold": "0", "low_stock": false },
      "products": [ { "...": "same object" } ],
      "count": 1
    }
  }
}
```

## 5. Missing payment information (clarification)

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"shop_123","text":"রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি।","speak":false}'
```

```json
{
  "status": "needs_clarification",
  "intent": "add_sale",
  "missing_fields": ["payment_received"],
  "clarification_code": "MISSING_PAYMENT_INFO",
  "requires_confirmation": false,
  "confirmation": null,
  "reply_text": "Rahul কি পুরো ৫০০ টাকা দিয়েছে, নাকি কিছু টাকা বাকি আছে?",
  "tool": null,
  "error": null
}
```

The partial request is stored as a draft; the next turn may simply be "২০০ টাকা দিয়েছে।" and the
agent merges it and asks for confirmation.

## 6. Unsupported language

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/text/turn \
  -H "Content-Type: application/json" \
  -d '{"shop_id":"shop_123","text":"சர்க்கரை ஸ்டாக் எவ்வளவு?","speak":false}'
```

```json
{
  "status": "unsupported_language",
  "detected_language": "ta-IN",
  "response_language": "en-IN",
  "reply_text": "I can understand Bengali, Hindi and English. Please tell me your request in one of these languages.",
  "tool": null,
  "error": { "code": "UNSUPPORTED_LANGUAGE", "message": "Language ta-IN is not supported.", "retryable": false }
}
```

## 7. Speech recognition failure

`POST /api/v1/voice/turn` with an audio file while Sarvam STT is unavailable or returns nothing:

```json
{
  "status": "failed",
  "transcript": "",
  "reply_text": "I could not hear that clearly. Please say it again.",
  "reply_audio_base64": null,
  "tool": null,
  "error": { "code": "STT_FAILED", "message": "Sarvam request timed out after 20.0s", "retryable": true }
}
```

(The reply is in the conversation's last language — Bengali or Hindi for a shop that has been
speaking those.)

## 8. Replay with `request_id`

Send the same request twice with the same `conversation_id` and `request_id`:

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "turn_id": "turn_0a1b2c3d4e5f6071",
  "duplicate_request": true,
  "status": "needs_confirmation",
  "confirmation": { "id": "cfm_3f2a1b4c5d6e7f80", "intent": "add_sale", "expires_at": "2026-12-24T16:45:00+00:00" },
  "reply_text": "নতুন কাস্টমার Rahul যোগ হবে। Rahul নামে ৫০০ টাকার বিক্রি হয়েছে। ..."
}
```

The `turn_id`, `confirmation.id` and audio are the original ones; no Sarvam call is made.

## 9. Conversation snapshot and delete

```bash
curl -s http://127.0.0.1:8001/api/v1/conversations/conv_9f1c2d3e4a5b6c7d
```

```json
{
  "conversation_id": "conv_9f1c2d3e4a5b6c7d",
  "shop_id": "shop_123",
  "language": "hi-IN",
  "turn_counter": 4,
  "pending": null,
  "draft": null,
  "turns": [
    { "role": "user", "text": "চীनी का स्टॉक कितना बचा है?", "ts": "2026-12-24T16:31:02+00:00", "language": "hi-IN", "intent": "check_inventory", "status": "completed" },
    { "role": "assistant", "text": "Chini का स्टॉक १२.५ किलो है।", "ts": "2026-12-24T16:31:03+00:00", "language": "hi-IN", "intent": "check_inventory", "status": "completed" }
  ],
  "updated_at": "2026-12-24T16:31:03+00:00"
}
```

```bash
curl -s -X DELETE http://127.0.0.1:8001/api/v1/conversations/conv_9f1c2d3e4a5b6c7d
# {"deleted": true, "conversation_id": "conv_9f1c2d3e4a5b6c7d"}
```

## 10. HTTP error examples

```json
// 422 — no audio and no text
{ "detail": { "code": "EMPTY_INPUT", "message": "Send an audio file, a text field, or both." } }

// 413 — audio too large
{ "detail": { "code": "AUDIO_TOO_LARGE", "message": "Audio exceeds 26214400 bytes. Send a clip of 30 seconds or less." } }

// 409 — conversation belongs to another shop
{ "detail": { "code": "CONVERSATION_SHOP_MISMATCH", "message": "This conversation belongs to a different shop." } }

// 404 — unknown conversation on /confirm
{ "detail": { "code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found." } }
```

## 11. One-call shell script

`examples/curl_examples.sh` runs the main flow (health → sale → confirm → balance → duplicate
confirm) against a local server and prints the JSON responses.
