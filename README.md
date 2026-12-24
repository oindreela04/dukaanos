<div align="center">

# 🏪 DukaanOS

### *Your entire shop. One conversation away.*

**Multilingual, Voice-First AI Operating System for India's Kirana Stores & Small Retailers**

[![Live App](https://img.shields.io/badge/Live%20App-dukaanos.oindreelas.workers.dev-059669?style=for-the-badge&logo=cloudflare&logoColor=white)](https://dukaanos.oindreelas.workers.dev)
[![Sarvam AI](https://img.shields.io/badge/Powered%20by-Sarvam%20AI-EA580C?style=for-the-badge)](https://www.sarvam.ai)
[![Tests](https://img.shields.io/badge/Backend%20Tests-110%20Passed-0D9488?style=for-the-badge&logo=pytest&logoColor=white)](#testing)
[![Stack](https://img.shields.io/badge/React%2019%20%2B%20FastAPI%20%2B%20PostgreSQL-0B132B?style=for-the-badge)](#architecture)

**Speak naturally in বাংলা (Bengali) · हिन्दी (Hindi) · English**

[🚀 Try Live App](https://dukaanos.oindreelas.workers.dev) · [🎬 Demo Video](#-demo-video) · [🏗️ Architecture](#architecture) · [⚡ Quick Start (Windows & Mac/Linux)](#local-setup) · [☁️ Deployment](#production-deployment)

</div>

---

## 🌐 Live Working Application

> **Single Public URL (Frontend + API + PostgreSQL + Live Sarvam AI):**
> **👉 https://dukaanos.oindreelas.workers.dev**

No separate backend URL needed — Cloudflare Workers serves the 3D Desi React SPA and reverse-proxies all `/api/*` requests (auth, database queries, and live microphone audio uploads) to our FastAPI + PostgreSQL backend on Render.

---

## 🎬 Demo Video

> **📹 Watch the 90-Second Product Demo:**
>
> *[Replace this link with your recorded YouTube / Loom / Google Drive demo link after recording]*
>
> 🔗 **Demo Video Link:** `https://youtu.be/YOUR_DEMO_VIDEO_ID`

<details>
<summary><strong>🎙️ 90-Second Hackathon Demo Walkthrough Script (Click to expand)</strong></summary>

1. **0:00–0:15 — Open Live App (`https://dukaanos.oindreelas.workers.dev`)**
   - Show the 3D tilting Bengali voice-bill card on the login screen → click **Create Shop** (e.g. *Maa Tara Kirana Store*, Bengali).
2. **0:15–0:45 — Live Bengali Voice Sale + Udhaar (Sarvam Saaras v4 + Sarvam-105B + Bulbul v3)**
   - Open **Voice Assistant** → tap the **3D Mandala Voice Orb** → speak in Bengali:
     > *"আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।"*
   - Show Saaras v4 transcription + confirmation card (`₹500 Sale, ₹200 Paid, ₹300 Due`) → tap **Confirm & Save** (or say *"হ্যাঁ"*).
   - Let Bulbul v3 speak the Bengali confirmation aloud!
3. **0:45–1:05 — Real-Time Database Balance Query & Bahi-Khata**
   - Tap the 3D Orb again → ask: *"রাহুলের কাছে কত টাকা বাকি?"*
   - DukaanOS queries PostgreSQL and replies in Bengali: *"Rahul এর কাছে ৩০০ টাকা বাকি।"*
   - Switch to **Dashboard** (3D KPI cards show `₹500` Revenue, `₹200` Cash Received, `₹300` Outstanding) and **Udhaar Ledger** (show Rahul's running balance + draft an approval-gated Bengali WhatsApp reminder).
4. **1:05–1:30 — Inventory, Expenses & Printable Receipt**
   - Show **Sales & Billing** (printable receipt with discount support), **Inventory** (low-stock restock suggestions), and **Reports** (Revenue vs Cash Received vs Estimated Gross Profit).

</details>

---

## 💡 The Problem & Our Solution

India has **12M+ kirana stores and family-run shops**, yet traditional POS/billing software fails them because it requires typing in English on cluttered desktop menus during peak customer rush.

**DukaanOS** replaces complex billing forms with a **voice-first digital Bahi-Khata (খাতা / बही-खाता)**:
- Shopkeepers simply speak in **Bengali, Hindi, English, or code-mixed sentences**.
- **Sarvam AI** transcribes, understands intent, and speaks back in the shopkeeper's language.
- **Deterministic Python + Integer-Paise Accounting** handles every calculation, database write, stock deduction, and report — the LLM **never** invents financial numbers or writes without confirmation.

### Verified Live Bengali End-to-End Flow

```text
Shopkeeper (voice): "আজ রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি। সে ২০০ টাকা দিয়েছে।"
   ├── Saaras v4 STT      (243 ms) → "আজ রাহুলকে 500 টাকার মাল বিক্রি করেছি, সে 200 টাকা দিয়েছে।" (bn-IN)
   ├── Sarvam-105B LLM    (399 ms) → intent: add_sale | customer: Rahul | total: 500 | paid: 200
   ├── Confirmation Gate           → "নতুন কাস্টমার Rahul যোগ হবে। ... এই লেনদেনটি সংরক্ষণ করব?"
   ├── Shopkeeper: "হ্যাঁ" / Confirm
   ├── Atomic PostgreSQL Write     → Sale INV-202612-0001 (₹500) + Payment (₹200) + Udhaar (₹300)
   └── Bulbul v3 TTS               → Spoken Bengali: "নতুন কাস্টমার Rahul যোগ হয়েছে। লেনদেনটি সংরক্ষণ হয়েছে। Rahul এর কাছে ৩০০ টাকা বাকি।"

Follow-up query: "রাহুলের কাছে কত টাকা বাকি?"
   └── PostgreSQL Read → "Rahul এর কাছে ৩০০ টাকা বাকি।"
```

---

## ✨ Core Modules

| Module | What It Does (100% Database-Backed) |
|---|---|
| **🎙️ 3D Voice Assistant** | Audio-reactive 3D Mandala Voice Orb, automatic language detection (`bn-IN`, `hi-IN`, `en-IN`), 20 intents / 17 tools, draft merging, confirmation gate, spoken Bulbul replies, typed fallback. |
| **📊 3D Desi Dashboard** | Interactive 3D tilt KPI cards: Today's Revenue, Cash Received, Total Udhaar Outstanding, Expenses, Estimated Gross Profit (with cost-coverage %), Monthly Revenue, Total Customers, Total Products, 7/30-day charts, low-stock alerts. |
| **🧾 Sales & Billing** | Multi-item bills, product picker, **discounts**, partial/credit payments, automatic inventory deduction, voiding (restores stock & reverses payment), and **printable receipts** (`/sales/:id/receipt`). |
| **📒 Udhaar Ledger (খাতা / बही-खाता)** | Customer profiles, search, full transaction history with running balances, partial/full repayments, and **approval-gated payment reminders** in Bengali/Hindi/English with WhatsApp & SMS launch links. |
| **📦 Inventory Management** | Add/edit products (SKU, unit, purchase & selling price), stock updates (restock / adjustment / exact set with negative-stock protection), movement audit trail, and restock suggestions. |
| **💸 Expense Tracking** | Categorized daily/monthly shop expenses with category breakdown charts. |
| **📈 Business Intelligence** | Daily & monthly reports, best-selling products, outstanding credit report, and audit logs (`GET /api/reports/audit-logs`). Never confuses Revenue with Cash Received or Profit. |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    U["Shopkeeper (Mobile / Desktop Browser)"] -->|"Single Public URL (https://dukaanos.oindreelas.workers.dev)"| CF["Cloudflare Worker + Static Assets"]
    CF -->|"Static SPA (React 19 + Vite + Tailwind v4)"| U
    CF -->|"/api/* Reverse Proxy (Auth, Cookies, Audio)"| API["FastAPI Backend (Render)"]
    API -->|"SQLAlchemy 2 + Alembic (Integer Paise)"| DB[("PostgreSQL (Render) / SQLite (Local)")]
    API -->|"POST /speech-to-text (saaras:v4)"| S1["Sarvam Saaras STT"]
    API -->|"POST /v2/chat/completions (sarvam-105b)"| S2["Sarvam 105B Reasoning"]
    API -->|"POST /text-to-speech (bulbul:v3)"| S3["Sarvam Bulbul TTS"]
```

### Sarvam AI Integration Details

- **Client**: [`backend/voice_engine/sarvam/client.py`](backend/voice_engine/sarvam/client.py) (`httpx.AsyncClient` with `api-subscription-key` header, retries on `429`/`5xx`, explicit handling of `402` credits and `403` auth errors).
- **Routes**: `POST /api/voice/transcribe` (direct Saaras v4 STT), `POST /api/v1/voice/turn`, `POST /api/v1/text/turn`, `POST /api/v1/confirm`, `GET /api/v1/conversations/{id}`, `GET /api/v1/tools`.
- **Financial Safety**: All money stored as integer **paise** (`BigInteger`); all write intents require explicit user confirmation; atomic idempotency keys (`voice_tool_executions` + `Idempotency-Key` header) prevent duplicate sales or payments; every query is strictly scoped to `shop_id`.

---

## ⚡ Local Setup

### Prerequisites
- **Python 3.11 or 3.12** (`python --version`)
- **Node.js 20+** (`node --version`)
- **Sarvam AI API Key** from [indus.sarvam.ai](https://indus.sarvam.ai) *(manual modules work without it; required for live Voice AI)*

### Windows (PowerShell)

**1. Clone the repository**
```powershell
git clone https://github.com/oindreela04/dukaanos.git
cd dukaanos
```

**2. Start the Backend (Terminal 1)**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend\.env and add your SARVAM_API_KEY=...
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

**3. Start the Frontend (Terminal 2)**
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open **`http://localhost:5173`** in your browser and click **Create Shop**!

### macOS / Linux

```bash
# Terminal 1 — Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Add SARVAM_API_KEY=...
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm install
cp .env.example .env
npm run dev
```

---

## 🧪 Testing

DukaanOS ships with **110 automated backend tests** covering all 17 voice tools, Bengali/Hindi/English datasets, exact Rahul ₹500/₹200 → ₹300 partial-payment accounting, inventory deduction & voiding, discounts, negative-stock guards, audit logs, idempotency, shop isolation, and SQLite persistence across restarts:

```powershell
# Windows PowerShell
cd backend
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="."
pytest -v
```

```bash
# macOS / Linux
cd backend && PYTHONPATH=. .venv/bin/pytest -v
```

Verify a live deployment end-to-end through the single Cloudflare URL:
```bash
python scripts/verify_live_deployment.py https://dukaanos.oindreelas.workers.dev
```

---

## ☁️ Production Deployment

### 1. Backend + PostgreSQL on Render
- Connect this repository on [dashboard.render.com](https://dashboard.render.com) → **New → Blueprint** ([`render.yaml`](render.yaml) provisions both `dukaanos-db` PostgreSQL and `dukaanos-api` FastAPI automatically).
- Add `SARVAM_API_KEY` under `dukaanos-api` → **Environment**.

### 2. Single-URL Frontend + `/api/*` Proxy on Cloudflare Workers
- [`wrangler.toml`](wrangler.toml) + [`cloudflare-worker.ts`](cloudflare-worker.ts) serve the React SPA (`frontend/dist`) and proxy `/api/*` to Render with production security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy: microphone=(self)`).
- Connect `oindreela04/dukaanos` in Cloudflare **Workers & Pages**:
  - **Build command**: `cd frontend && npm install && npm run build`
  - **Deploy command**: `npx wrangler deploy`
- See [`docs/CLOUDFLARE_DEPLOY.md`](docs/CLOUDFLARE_DEPLOY.md) for full details.

---

## 📁 Project Structure

```text
dukaanos/
├── cloudflare-worker.ts      # Single-URL Cloudflare Worker (/api/* proxy + SPA + security headers)
├── wrangler.toml             # Cloudflare Workers Builds config
├── render.yaml               # Render Blueprint (FastAPI + PostgreSQL)
├── backend/
│   ├── alembic/              # Database migrations (SQLite & PostgreSQL)
│   ├── app/                  # FastAPI routers, SQLAlchemy models, auth, business_tools, VoiceBackendAdapter
│   ├── voice_engine/         # Embedded Sarvam AI Voice Intelligence Engine (20 intents, 17 tools)
│   └── tests/                # 110 automated tests (business + voice engine + E2E integration)
├── frontend/
│   └── src/                  # React 19 + TS + Tailwind v4 + 3D Desi UI (Desi3D.tsx, 9 pages + Receipt)
├── scripts/
│   └── verify_live_deployment.py
└── docs/                     # API_CONTRACT.md, CLOUDFLARE_DEPLOY.md, voice_engine/
```

---

<div align="center">
Built for India's kirana stores &amp; small retailers · <strong>DukaanOS</strong>
</div>
