# DukaanOS

**Your entire shop. One conversation away.**

DukaanOS is a multilingual, voice-first AI operating system for Indian kirana stores and small retailers. Shopkeepers can record sales, manage customer udhaar (credit), track inventory, log expenses, and inspect real-time profit reports naturally in **Bengali (বাংলা)**, **Hindi (हिन्दी)**, or **English**, powered by **Sarvam AI**.

---

## Features

- **Voice Business Assistant (Sarvam AI)**:
  - **Saaras v4** (`saaras:v4`) speech-to-text with automatic language detection and shop-specific keyterms
  - **Sarvam-105B** (`sarvam-105b`) structured tool calling across 11 shop intents
  - **Bulbul v4 Flash** (`bulbul:v4-flash`) spoken confirmations in Bengali, Hindi, and English with response caching to conserve credits
  - Confirmation gate for ambiguous, large (>₹10,000), or duplicate entries + typed fallback
- **Sales & Billing**: Cash, UPI, partial-payment, and full-credit sales, automatic stock deduction, voiding with stock restoration, and printable receipts (`/sales/:id/receipt`).
- **Udhaar Ledger**: Customer search, transaction history with running balances, partial/full payment collection, and approval-gated payment reminders with WhatsApp & SMS links (never auto-sent without approval).
- **Inventory Management**: Product catalog with purchase/selling prices, stock updates (restock/adjustment/set), low-stock alerts, movement history, and restock suggestions.
- **Expense Tracking**: Categorized expenses with daily/monthly summaries and charts.
- **Business Intelligence**: Strictly database-computed reports distinguishing **Revenue**, **Cash Received**, **Credit Given**, **Expenses**, and **Estimated Gross Profit** (only where purchase cost is known).
- **Security & Reliability**: Shop-level data isolation, PBKDF2-SHA256 password hashing, bearer sessions, integer-paise decimal-safe accounting, idempotency keys, and atomic database transactions.

---

## Folder Structure

```text
dukaanos/
├── backend/
│   ├── alembic/                  # Database migrations (SQLite & PostgreSQL ready)
│   ├── alembic.ini
│   ├── app/
│   │   ├── config.py             # Env-based settings (SARVAM_API_KEY never hard-coded)
│   │   ├── database.py           # SQLAlchemy engine (SQLite WAL / PostgreSQL)
│   │   ├── models.py             # 14 relational tables with shop_id isolation
│   │   ├── money.py              # Decimal-safe integer paise & milli-unit helpers
│   │   ├── auth.py               # PBKDF2 hashing & session token auth
│   │   ├── schemas.py            # Pydantic v2 request/response models
│   │   ├── main.py               # FastAPI app, CORS, health & status routes
│   │   ├── routers/              # auth, customers, sales, inventory, expenses, reports, reminders, voice
│   │   └── services/
│   │       ├── sarvam_service.py # Official Sarvam REST client (Saaras, 105B, Bulbul)
│   │       ├── intent_parser.py  # Structured 11-intent tool definitions
│   │       ├── business_tools.py # Deterministic DB operations & BI queries
│   │       ├── replies.py        # Trilingual reply templates from real DB results
│   │       └── voice_service.py  # End-to-end voice orchestrator
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_business_operations.py
│   │   └── test_voice_pipeline.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/           # Layout (Lenis smooth scroll + mobile bottom nav), UI primitives
│   │   ├── context/AuthContext.tsx
│   │   ├── lib/                  # Typed API client & Indian Rupee formatter
│   │   ├── pages/                # Auth, Dashboard, Voice, Sales, Receipt, Ledger, Inventory, Expenses, Reports, Settings
│   │   ├── types.ts
│   │   └── App.tsx
│   ├── package.json
│   ├── vite.config.ts
│   ├── vercel.json
│   └── .env.example
├── docs/API_CONTRACT.md
├── render.yaml
└── README.md
```

---

## Local Setup on Windows (PowerShell + VS Code)

### Prerequisites
- Python 3.11+ (`python --version`)
- Node.js 20+ (`node --version`)
- A Sarvam AI API key from [indus.sarvam.ai](https://indus.sarvam.ai) (optional for manual features, required for live voice STT/LLM/TTS)

### 1. Backend Setup (PowerShell Terminal 1)

```powershell
cd dukaanos\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `backend\.env` in VS Code and set your Sarvam API key:
```env
SARVAM_API_KEY=your_real_sarvam_key_here
```

Run database migrations and start the backend:
```powershell
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Verify backend is running: open `http://localhost:8000/api/health` (returns `{"status":"ok"}`) and `http://localhost:8000/docs`.

### 2. Frontend Setup (PowerShell Terminal 2)

```powershell
cd dukaanos\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open **`http://localhost:5173`** in your browser, click **Create Shop**, and start using DukaanOS!

### 3. Run Backend Tests (PowerShell)

```powershell
cd dukaanos\backend
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="."
pytest -v
```

---

## Deploying to Render (Backend) & Vercel (Frontend)

### Backend on Render
1. Push this repository to GitHub.
2. In Render, click **New → Blueprint** (or **New → Web Service** pointing to `backend/`).
3. `render.yaml` configures:
   - Build command: `pip install -r requirements.txt && alembic upgrade head`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add environment variables in Render Dashboard:
   - `SARVAM_API_KEY`: your Sarvam API key
   - `DATABASE_URL`: your Render PostgreSQL connection string (`postgresql+psycopg://...`; add `psycopg[binary]` to `requirements.txt` when switching to Postgres)
   - `CORS_ORIGINS`: your Vercel frontend URL, e.g. `https://dukaanos.vercel.app`

### Frontend on Vercel or Cloudflare Pages
- **Vercel**: Import the GitHub repo, set Root Directory to `frontend`, set `VITE_API_BASE_URL` to your Render backend URL, and deploy (`frontend/vercel.json` handles SPA rewrites).
- **Cloudflare Pages + Edge Proxy**: See [`docs/CLOUDFLARE_DEPLOY.md`](docs/CLOUDFLARE_DEPLOY.md). Includes `frontend/wrangler.toml` and `frontend/functions/api/[[path]].ts` (Cloudflare Pages Function proxying `/api/*` to `BACKEND_API_URL`):
  ```powershell
  cd dukaanos\frontend
  npm run build
  npx wrangler pages secret put BACKEND_API_URL --project-name dukaanos
  npx wrangler pages deploy dist --project-name dukaanos
  ```
