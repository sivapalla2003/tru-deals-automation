# Deployment Guide (GitHub + Neon + Render — ₹0/mo)

## 1. Create Private GitHub Repository (`tru-deals-automation`)

> Note: `gh` CLI was not installed on this workstation. Create the private repo via GitHub web UI or install GitHub CLI.

1. Go to https://github.com/new
2. Repository name: **`tru-deals-automation`**
3. Visibility: **Private**
4. Do **NOT** initialize with README/.gitignore (already present locally).
5. Push your local repo:
   ```powershell
   cd C:\Users\91630\.gemini\antigravity\scratch\tru-deals-automation
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/tru-deals-automation.git
   git push -u origin main
   ```
6. GitHub Actions CI (`.github/workflows/ci.yml`) automatically runs `ruff`, `pytest`, TypeScript check, `vitest`, Vite production build, and Gitleaks secret scanning.

## 2. Create Free Persistent PostgreSQL (Neon)

1. Go to https://neon.tech → New Project → Region: **Singapore**.
2. Copy the `DATABASE_URL` connection string (`postgresql://...`).

## 3. Deploy to Render (Single Free Docker Web Service)

1. Log in at https://dashboard.render.com
2. Click **New → Blueprint** → connect your private `tru-deals-automation` GitHub repo.
3. Render automatically reads `render.yaml` (`plan: free`, `runtime: docker`, `healthCheckPath: /health`).
4. Set required environment variables in Render Dashboard:
   - `DATABASE_URL` → Neon connection string
   - `PUBLIC_BASE_URL` → `https://<your-service>.onrender.com`
   - `CORS_ORIGINS` → `https://<your-service>.onrender.com`
   - Optional: `FIRST_RUN_SETUP_TOKEN` (extra protection for `/api/auth/setup`)
   - Later when ready: `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `AMAZON_CREATORS_API_*`
5. Keep `AUTO_POST_ENABLED=false`, `SOURCE_PERMISSION_CONFIRMED=false`, `DESTINATION_APPROVAL_CONFIRMED=false` until verified.
6. Deploy and verify:
   - `https://<your-service>.onrender.com/health` returns `{"status": "ok", "database": {"connected": true, "dialect": "postgresql"}}`
   - HTTPS lock valid, login/first-run setup works, dashboard loads cleanly.
   - Link generation and CSV report import work persistently across restarts.
