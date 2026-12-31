# Troubleshooting Guide

- **Render fails to start with `DATABASE_URL must be configured`:**  
  In production (`APP_ENV=production`), Tru_deals refuses to fall back to ephemeral SQLite. Add your Neon PostgreSQL `DATABASE_URL` in Render Dashboard → Environment.
- **Telegram `403 Forbidden` or `bot is not an administrator`:**  
  Open `@tru_deals` → Administrators → Add your bot → enable **Post Messages**, then re-run **Test Connection** in the Integration Setup Wizard.
- **Publishing blocked with `Destination channel Amazon approval is not yet confirmed`:**  
  List `https://t.me/tru_deals` in Amazon Associates Central first, then confirm Step 2 in the Integration Setup Wizard.
- **Webhook returns `403 Invalid webhook secret token`:**  
  Ensure `TELEGRAM_WEBHOOK_SECRET` matches the token passed when calling **Set Webhook**.
- **Duplicate report upload rejected:**  
  Expected anti-double-counting protection based on SHA-256 hash. To reprocess intentionally, tick **Allow safe reprocessing** on the preview screen.
- **PowerShell `npm.ps1 cannot be loaded` on Windows:**  
  Run `npm.cmd` and `npx.cmd` instead of `npm` / `npx`.
- **Job stuck in `ambiguous`:**  
  Happened due to a Telegram timeout or server restart mid-publish. Check `@tru_deals` first to confirm the post wasn't already sent before clicking **Retry**.
