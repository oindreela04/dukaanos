# DukaanOS — Cloudflare Deployment Guide

## Architecture & Compatibility

- **Frontend (React + Vite + TypeScript)**: Deployed directly to **Cloudflare Pages** using `frontend/wrangler.toml`.
- **Edge API Proxy**: `frontend/functions/api/[[path]].ts` runs on **Cloudflare Pages Functions (Workers runtime)** and forwards `/api/*` (including multipart audio uploads for `/api/voice/transcribe` and `/api/v1/voice/turn`) to your Python FastAPI backend (`BACKEND_API_URL`). This keeps `SARVAM_API_KEY` strictly on the backend and eliminates browser CORS issues.
- **Backend (Python FastAPI + SQLAlchemy + Alembic + Sarvam Voice Engine)**:
  - Native V8 Cloudflare Workers do not support compiled C-extension Python packages (`pydantic-core`, `sqlalchemy` native drivers, `uvicorn`).
  - **Recommended production host for the FastAPI backend**: **Render** (using `render.yaml` + Render Managed PostgreSQL) or **Cloudflare Containers**, connected to Cloudflare Pages via `BACKEND_API_URL`.
- **Database Migration Safety**:
  - Local MVP uses SQLite (`DATABASE_URL=sqlite:///./dukaanos.db`).
  - Before moving to PostgreSQL (or Cloudflare D1 in a future TypeScript Worker rewrite), run `alembic upgrade head` against the target database and never drop existing SQLite files without backing up `dukaanos.db` and `data/voice_state.db`.

---

## Step 1 — Deploy the FastAPI Backend (Render)

1. Push your repository to GitHub.
2. In Render, select **New → Blueprint** and select your `dukaanos` repo (`render.yaml` is detected automatically).
3. Configure secrets in Render Dashboard (**never commit secrets**):
   - `SARVAM_API_KEY` = your Sarvam AI API key
   - `DATABASE_URL` = your PostgreSQL URL (`postgresql+psycopg://...`)
   - `CORS_ORIGINS` = `https://dukaanos.pages.dev` (your Cloudflare Pages URL)
4. Verify `https://<your-render-url>/api/health` returns `{"status":"ok"}`.

---

## Step 2 — Deploy the Frontend + Edge Proxy to Cloudflare Pages

### Local Build & Deploy (PowerShell or Bash)

```powershell
cd dukaanos\frontend
npm install
npm run build

# Authenticate with Cloudflare once
npx wrangler login

# Create the Pages project (first time only)
npx wrangler pages project create dukaanos --production-branch main

# Set the backend URL secret for the Pages Function proxy
npx wrangler pages secret put BACKEND_API_URL --project-name dukaanos
# (Paste your Render backend URL, e.g. https://dukaanos-api.onrender.com)

# Deploy dist/ + functions/ to Cloudflare Pages
npx wrangler pages deploy dist --project-name dukaanos
```

### Verify Live Deployment

1. Open `https://dukaanos.pages.dev`.
2. Verify `https://dukaanos.pages.dev/api/health` returns `{"status":"ok"}` via the Cloudflare Pages Function proxy.
3. Verify `https://dukaanos.pages.dev/api/system/status` shows `"sarvam_configured": true`.
4. Register a shop, open **Voice Assistant**, allow microphone permission, and speak in Bengali, Hindi, or English.
