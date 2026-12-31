# Tru_deals Project Status

> Last updated: December 31, 2026 — **LIVE IN PRODUCTION**

| Feature / Component | Classification | Verified Evidence |
| :--- | :--- | :--- |
| Production Render Web Service | **Active and verified** | `https://tru-deals-automation.onrender.com` (`/health` HTTP `200`, `env: production`) |
| Neon Free PostgreSQL 18.7 (Singapore) | **Active and verified** | Project `broad-sun-68173673`, **25/25 tables**, `dialect: postgresql`, Expires: Never |
| Private GitHub Repository & CI | **Active and verified** | `https://github.com/sivapalla2003/tru-deals-automation` (`main` at `9a08dda`) |
| HTTPS & Security Headers | **Active and verified** | `HSTS`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `/api/docs` disabled (`404`) |
| Auth & Protected Endpoints | **Active and verified** | `/api/auth/status` (`setup_required: true`), unauth routes return `401`, webhook bad secret returns `403` |
| Backend Lint & Unit Tests | **Active and verified** | Ruff `0 errors`, Pytest **`38 passed, 0 failed`** (`--timeout=60`, `2.28s`) |
| Frontend Build & Unit Tests | **Active and verified** | `tsc --noEmit` `0 errors`, Vitest **`3/3`**, Vite build succeeded (`7.92s`) |
| Telegram Bot (`@TruDealsAutomationBot`) | **Active and verified** | Admin verified on `@tru_deals` (`can_post_messages: true`) — verify rotated token in Wizard Step 5 |
| Gemini AI (`gemini-flash-lite-latest`) | **Active and verified** | Verified HTTP `200` EN+TE caption — verify rotated key in Wizard Step 8 |
| Affiliate Link Generator (`genztrudeals-21`) | **Active and verified** | Single/bulk, SSRF protection, tag stripping, exact single tag |
| Report Import Center & Earnings Analytics | **Active and verified** | CSV/TSV/XLSX, SHA-256 deduplication, `Decimal` arithmetic |
| RSS/Atom Authorized Deal Feed Adapter | **Active and verified** | `POST /api/automation/poll-feeds` (XXE & SSRF protected) |
| First-Run Admin Password Setup | **Ready for owner** | Open `https://tru-deals-automation.onrender.com` and create owner login |
| Amazon Destination Approval (`@tru_deals`) | **Implemented but awaiting authorization** | Confirm Step 2 in Integration Setup Wizard after listing channel in Associates Central |
| Source Channel (`@iamprasadtech`) | **Implemented but awaiting authorization** | Kept disabled (`permission_pending`) until explicit permission confirmed |
| Live Automatic Telegram Publishing | **Implemented but awaiting authorization** | One-click `START AUTOMATIC DEAL PUBLISHING` ready once approval confirmed |
| Amazon Creators API | **Awaiting credentials** | OAuth 2.0 client ready (v3.2 LwA / v2.2 Cognito) |
| Automatic Amazon Reporting Sync API | **Unsupported by provider** | Manual CSV/TSV/XLSX import implemented |
| Monthly Infrastructure Cost | **₹0 / month** | Render Free Web Service + Neon Free PostgreSQL (note 15-min idle sleep) |
