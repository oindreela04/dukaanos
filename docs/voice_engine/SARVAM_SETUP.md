# Sarvam services, models and API requirements

Checked against the official Sarvam API documentation and the live endpoint in **December 2026**.
Model IDs change; re-check `https://docs.sarvam.ai/api/getting-started/models` before upgrading.

Base URL: `https://api.sarvam.ai` · Authentication header: `api-subscription-key: <SARVAM_API_KEY>`
(the Chat Completions endpoint also accepts `Authorization: Bearer <key>` for OpenAI-compatible
tooling). Get a key from `https://dashboard.sarvam.ai` → API keys.

## 1. Services used

| Job in DukaanOS | Sarvam API | Model ID | Configured by |
|---|---|---|---|
| Speech to text | `POST /speech-to-text` | `saaras:v4` | `SARVAM_STT_MODEL` |
| Intent extraction (reasoning) | `POST /v2/chat/completions` | `sarvam-105b` | `SARVAM_LLM_MODEL` |
| Text to speech | `POST /text-to-speech` | `bulbul:v3` | `SARVAM_TTS_MODEL` |

### Model notes (important)

- **Sarvam-M (`sarvam-m`) and Sarvam-30B (`sarvam-30b`) are retired.** The API rejects them with
  `Model 'sarvam-m' has been deprecated. Please use one of the available models instead: sarvam-105b.`
  Do not use them in new configuration.
- **`sarvam-105b`** — flagship chat model, 128K context, hybrid reasoning (on by default at `low`),
  structured outputs and tool calling. Used here for structured intent extraction.
- **`sarvam-105b-conversations`** — the same weights post-trained for real-time dialogue and voice
  agents, 32K context, reasoning always off. Set `SARVAM_LLM_MODEL=sarvam-105b-conversations` for
  lower latency; the client omits `reasoning_effort` for this model. Both models accept the same
  OpenAI-compatible request shape, so the extraction call works unchanged.
- **`saaras:v4`** — speech-to-text with auto language detection, code-mixing support and modes
  (`transcribe`, `translate`, `verbatim`, `translit`, `codemix`). The REST endpoint accepts clips up
  to 30 seconds; longer audio must use the batch job API (not wired into this package).
- **`bulbul:v3`** — TTS for 11 languages (including `bn-IN`, `hi-IN`, `en-IN`); one speaker name
  (`shubh` by default) works across all of them. **`bulbul:v4-flash`** is the newer model with
  persona voices whose speaker ids look like `roopa_bn_conversational` (speaker ids are
  model-specific; a v3 name fails on v4 and vice versa). If you switch to `bulbul:v4-flash`, also set
  a matching `SARVAM_TTS_SPEAKER`.

## 2. Speech to text — `POST /speech-to-text`

`Content-Type: multipart/form-data`

| Field | Value sent by this package | Notes |
|---|---|---|
| `file` | the uploaded audio bytes | wav, mp3, aac, aiff, ogg, opus, flac, mp4/m4a, amr, wma, webm, PCM |
| `model` | `saaras:v4` | |
| `mode` | `transcribe` | keeps the spoken language and script; numbers as digits |
| `language_code` | `unknown` | auto-detect; the response carries the detected code |
| `keyterms` | omitted | optional JSON array of up to 50 terms for rare names |

Response fields used: `transcript`, `language_code`, `language_probability`, `request_id`.

```
curl -X POST https://api.sarvam.ai/speech-to-text \
  -H "api-subscription-key: $SARVAM_API_KEY" \
  -F file=@turn.webm -F model=saaras:v4 -F mode=transcribe -F language_code=unknown
```

The detected `language_code` drives the reply language. A supported code (`bn-IN`, `hi-IN`,
`en-IN`) is used directly; a clearly different script in the transcript overrides it; an unsupported
code (e.g. `ta-IN`) produces `status: "unsupported_language"`.

## 3. Reasoning — `POST /v2/chat/completions`

OpenAI-compatible. The request this package sends for intent extraction:

```json
{
  "model": "sarvam-105b",
  "messages": [
    { "role": "system", "content": "<app/prompts/intent_extraction.md with date/shop/language filled in>" },
    { "role": "user", "content": "PARTIAL_REQUEST: {...}\n\nRECENT_CONVERSATION:\n...\n\nSHOPKEEPER_SAID: \"...\"" }
  ],
  "temperature": 0.1,
  "max_tokens": 1200,
  "reasoning_effort": "low",
  "response_format": {
    "type": "json_schema",
    "json_schema": {
      "name": "dukaan_intent",
      "strict": true,
      "schema": { "...": "app/core/intent_schema.py::EXTRACTION_JSON_SCHEMA" }
    }
  }
}
```

- `response_format` with `type: "json_schema"` and `strict: true` constrains the reply to the
  schema; the JSON arrives as a string in `choices[0].message.content`.
- `reasoning_effort` accepts `low`, `high`, `max` (or omit it). `sarvam-105b` reasons at `low` by
  default; the conversational model ignores the field.
- `x-session-affinity` (optional header) groups multi-turn requests for prompt-cache reuse; the
  client supports it via `chat(..., session_id=...)` but the extractor does not set it.
- Tool calling is supported (`tools`, `tool_choice`: `auto`, `none`, `required`, or a named
  function). This package exports function definitions (`app/tools/registry.py::openai_tools`) but
  the default pipeline does not send them; it uses the strict JSON intent instead.

Response fields used: `choices[0].message.content`, `choices[0].finish_reason`, `id`, `model`,
`usage`.

```
curl -X POST https://api.sarvam.ai/v2/chat/completions \
  -H "api-subscription-key: $SARVAM_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"sarvam-105b","messages":[{"role":"user","content":"What is the capital of India?"}]}'
```

### Why `sarvam-105b` for extraction

It supports strict structured outputs, reasoning and a 128K context, and it is the current
flagship for Indian-language understanding. The extraction prompt is in Bengali, Hindi and English
and the model is explicitly trained on native script, romanised and code-mixed input.

## 4. Text to speech — `POST /text-to-speech`

```json
{
  "text": "লেনদেনটি সংরক্ষণ হয়েছে। Rahul এর কাছে ৩০০ টাকা বাকি।",
  "language_code": "bn-IN",
  "model": "bulbul:v3",
  "speaker": "shubh",
  "pace": 1.0,
  "speech_sample_rate": 22050,
  "output_audio_codec": "mp3",
  "enable_preprocessing": true
}
```

- `text` 1–2500 characters; write Indic words in their own script (the reply composer does).
- `language_code` is required: `bn-IN`, `hi-IN`, `en-IN` (v3 also supports the other eight TTS
  languages).
- Response: `{"request_id": "...", "audios": ["<base64>"]}`. The client decodes the first entry and
  returns bytes; the API response exposes them as `reply_audio_base64` with `reply_audio_mime`
  (`audio/mpeg` for `mp3`).
- `enable_preprocessing: true` lets the model read numbers and English words naturally.
- `speaker` must belong to the chosen model (`shubh` is valid for `bulbul:v3`; for
  `bulbul:v4-flash` use ids such as `roopa_bn_conversational`, `aarti_hi_customer`,
  `simran_en_conversation`).

```
curl -X POST https://api.sarvam.ai/text-to-speech \
  -H "api-subscription-key: $SARVAM_API_KEY" -H "Content-Type: application/json" \
  -d '{"text":"नमस्ते","language_code":"hi-IN","model":"bulbul:v3","speaker":"shubh"}'
```

## 5. Error format and retry policy

Sarvam errors look like:

```json
{ "error": { "message": "Invalid or missing authentication credentials", "code": "invalid_api_key_error", "request_id": "20261224_..." } }
```

| HTTP | Meaning | Client behaviour |
|---|---|---|
| 400 | bad parameter | no retry → `SarvamError(status_code=400)` |
| 401 / 403 | key missing/invalid | no retry → `SarvamError` (`invalid_api_key_error`) |
| 402 | no credits | no retry → surfaced as `SarvamError` |
| 422 | unprocessable text | no retry |
| 429 | rate limit | retry with backoff (honours `Retry-After`, capped at 10 s) |
| 500 / 502 / 503 / 504 | service error | retry with exponential backoff |
| timeout / network | — | retry with exponential backoff, then `SARVAM_TIMEOUT` / `SARVAM_NETWORK_ERROR` |

Retries: `SARVAM_MAX_RETRIES` (default 2 → up to 3 attempts), delay
`min(8, 0.5 × 2^attempt) + jitter`. The pipeline maps a final STT failure to `STT_FAILED`, an LLM
failure to `LLM_FAILED`, and a TTS failure to the warning `TTS_FAILED` (the text reply is still
returned). Details: `docs/ERROR_HANDLING.md`.

## 6. Configuration checklist

1. `SARVAM_API_KEY` set in `.env`.
2. `SARVAM_STT_MODEL=saaras:v4`, `SARVAM_STT_MODE=transcribe`, `SARVAM_STT_LANGUAGE_CODE=unknown`.
3. `SARVAM_LLM_MODEL=sarvam-105b` (or `sarvam-105b-conversations`), `SARVAM_LLM_REASONING_EFFORT=low`.
4. `SARVAM_TTS_MODEL=bulbul:v3`, `SARVAM_TTS_SPEAKER=shubh`, `SARVAM_TTS_OUTPUT_CODEC=mp3`.
5. Restart the service and check `GET /api/v1/health` → `"sarvam_configured": true`.

## 7. Live smoke test (needs a key)

```python
# python scripts/smoke_sarvam.py   (run from the project root with .env configured)
import asyncio
from app.bootstrap import build_sarvam_client
from app.config import Settings

async def main():
    s = Settings.from_env()
    client = build_sarvam_client(s)
    try:
        chat = await client.chat(messages=[{"role": "user", "content": "Say namaste in Bengali."}], max_tokens=50)
        print("LLM:", chat.content)
        tts = await client.text_to_speech(text="নমস্কার", language_code="bn-IN")
        print("TTS bytes:", len(tts.audio_bytes), tts.content_type)
        with open("smoke_tts.mp3", "wb") as f:
            f.write(tts.audio_bytes)
        with open("smoke_tts.mp3", "rb") as f:
            stt = await client.transcribe(f.read(), filename="smoke_tts.mp3", content_type="audio/mpeg")
        print("STT:", stt.transcript, stt.language_code)
    finally:
        await client.aclose()

asyncio.run(main())
```

Expected: a short Bengali reply, a few KB of `audio/mpeg`, and a transcript close to "নমস্কার" with
`language_code` `bn-IN`. A 403 means the key is missing or wrong; a 402 means the account has no
credits.

## 8. Not covered here

- Pricing, rate limits and quotas: see the Sarvam dashboard and docs; they are account-specific and
  not hard-coded here.
- Batch STT for audio longer than 30 seconds (job API) is not integrated.
- `bulbul:v4-flash` persona selection is available by configuration but the default is `bulbul:v3`
  because one speaker name covers all three reply languages.
