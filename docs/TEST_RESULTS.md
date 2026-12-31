# Tru_deals — Verified Test Results

> All results below were actually executed and verified on December 31, 2026.

## 1. Backend Lint (Ruff)

- Command: `ruff check app tests --config pyproject.toml`
- Result: **`All checks passed!` (0 errors)**

## 2. Backend Unit & Mocked Integration Tests (Pytest)

- Command: `python -m pytest -vv --tb=short --timeout=60` (inside `backend/`)
- Subprocess runtime: **4.86s** (pytest execution: **2.18s**)
- **Passed:** `35`
- **Failed:** `0`
- **Skipped:** `0`
- **Timed out:** `0`
- **Warnings:** `2` (upstream deprecation notices in `opentelemetry._logs` and `starlette.testclient`)

Coverage areas verified:
- Valid `amazon.in` URL parsing, direct ASIN validation, third-party tag stripping, exact single `genztrudeals-21` tag enforcement
- Mocked short-link resolution & unsafe redirect blocking
- SSRF blocking (`127.0.0.1`, `localhost`, `169.254.169.254`, private IPs, `file://`, `javascript:`, embedded credentials, wrong domains `.com`/`flipkart.com`)
- Auth & security: unauthorized access `401`, CSRF enforcement `403`, public registration disabled after setup `403`, webhook secret verification `403`/`200`, secret redaction (TG tokens, `AIza`, `AQ.`, DB passwords)
- Automation gates: `@iamprasadtech` blocked (`skipped_unauthorized`), destination approval block, Emergency Stop block, duplicate cooldown detection, multiple products per message
- Mocked Telegram rate limit (`429 retry_after`) and ambiguous timeout handling (prevents blind duplicate retries)
- Gemini HTTP `429` quota exhaustion → deterministic bilingual fallback, missing price omitted, disclosure verified
- Report importer: INR `Decimal` parsing, CSV/XLSX imports, duplicate SHA-256 rejection, overlapping period row deduplication, signed return adjustments without double subtraction, division-by-zero handling, monthly payment reconciliation (₹1,000 threshold & ~60-day schedule)

## 3. Frontend Typecheck, Unit Tests & Production Build

- `tsc --noEmit`: **0 errors**
- `vitest run`: **`3 passed, 0 failed`** (`src/test/format.test.tsx`)
- `vite build`: **Succeeded in 8.80s** (`dist/index.html`, `dist/assets/index-BrYB_aO5.css`, `dist/assets/index-DGtxoVrR.js`)

## 4. Real External Integration Tests (Non-destructive / Read-Only)

- **Telegram Bot API (`getMe`, `getChat`, `getChatMember`):** **VERIFIED**
  - Bot: `Tru Deals Automation` (`@TruDealsAutomationBot`, ID `9135467315`)
  - Channel: `Tru_Deals` (`@tru_deals`)
  - Member status: `administrator` (`is_admin=true`, `can_post_messages=true`, `can_edit_messages=true`, `can_delete_messages=true`)
  - Public test posts sent: **0** (blocked safely pending Amazon destination approval confirmation)
- **Gemini API (`models.list` + live `generateContent`):** **VERIFIED**
  - `gemini-2.5-flash` returned HTTP 404 (deprecated for new keys).
  - Updated to **`gemini-flash-lite-latest`** → **HTTP 200 OK**, bilingual English + Telugu caption generated, disclosure verified, affiliate URL verified, unverified price omitted.
- **FastAPI + Built React SPA Smoke Test:** **VERIFIED**
  - `GET /health` → `200` (`database.connected: true`, `dialect: sqlite`, `timezone: Asia/Kolkata`)
  - `GET /` → `200` (SPA served with `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`)
  - `GET /api/auth/status` → `200` (`setup_required: true`)
  - `GET /api/dashboard/overview` (unauthenticated) → `401`

## 5. External Tests Not Yet Run (Missing Credentials / External Action)

- PostgreSQL (`DATABASE_URL`) live test — awaiting Neon free PostgreSQL URL
- Amazon Creators API live test — awaiting eligibility & credentials
- Authorized Telegram source channel ingestion — awaiting owner permission for `@iamprasadtech`
- GitHub push & CI run — awaiting private repo creation / GitHub CLI auth
- Render production deployment & HTTPS smoke check — awaiting GitHub push & Neon URL
