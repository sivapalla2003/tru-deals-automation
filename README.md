# Tru_deals — Affiliate Marketing Automation & Revenue Analytics Platform

**Tru_deals** is a production-oriented, compliance-first affiliate automation and revenue analytics platform built for **Amazon India (`amazon.in`)**, with tracking ID **`genztrudeals-21`**, bilingual **English + Telugu** captions, persistent PostgreSQL storage, and a **₹0/month** free-tier deployment architecture.

> **Important Compliance Status:**
> - Live Telegram posting (`@tru_deals`) is **OFF by default** until destination approval is confirmed in Amazon Associates Central.
> - Proposed source channel (`@iamprasadtech`) is preconfigured as **`permission_pending` (DISABLED)** until explicit permission is granted by the channel owner.
> - No fake earnings, clicks, reviews, discounts, or buyer identities are ever generated.

## Features

- **11-Page SaaS Dashboard** (React + TypeScript + Tailwind CSS + Recharts + TanStack Query, Deep Navy & Emerald theme, Light/Dark modes, mobile responsive).
- **Secure Owner Authentication** (Argon2id hashing, revocable HTTP-only session cookies, CSRF protection, first-run setup wizard — no default hardcoded passwords, no public registration).
- **Affiliate Link Generator** (Amazon.in URL / short link / ASIN validator, SSRF-safe redirect resolution, third-party tag stripping, single `tag=genztrudeals-21` enforcement, bulk mode, CSV export).
- **Deals Management** (manual submission, draft editor, bilingual caption regeneration, approve/reject/schedule/publish/retry/archive/bulk actions).
- **Automation Control Center** (global ON/OFF switch, manual vs automatic mode, Emergency Stop, daily limits, min post delay, IST quiet hours, category/price filters, duplicate cooldown, persistent job queue with exponential backoff).
- **Amazon Report Import Center** (CSV, TSV, XLSX upload with preview, header/type detection, column mapping, SHA-256 + row fingerprint deduplication, overlapping-period protection, signed INR return adjustments, transactional provenance).
- **Earnings Analytics & Payment Tracker** (authoritative `Decimal` arithmetic, zero double-subtraction, ₹1,000 NEFT threshold & ~60-day payout estimation, CSV export).
- **Integrations** (Telegram Bot API with webhook secret verification, Amazon Creators API OAuth 2.0 v3.2/v2.2 with caching, optional Google Gemini free-tier bilingual captions + deterministic fallback).
- **Future Marketplace Ready** (clean `MarketplaceProvider` interface with Flipkart placeholder disabled until approved).

## Quick Start (Local Development)

### Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. On first launch, complete the **First-Run Administrator Setup** screen.

## Deployment (₹0/mo Stack)

- **Code & CI:** Private GitHub repository `tru-deals-automation` + GitHub Actions
- **Database:** Free persistent PostgreSQL via **Neon** (1 GB, no 30-day expiration)
- **Web Service:** Single **Render Free** Docker web service serving both FastAPI API & built React SPA (`render.yaml`)

See [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) (English + Telugu) and [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) for step-by-step instructions.
