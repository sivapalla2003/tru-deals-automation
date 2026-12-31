# Free-Tier Limitations & Upgrade Path (₹0/month Budget)

| Component | Free-Tier Limit | Operational Impact |
| :--- | :--- | :--- |
| **Render Free Web Service** | 750 instance hrs/mo, 512 MB RAM | Spins down after **15 min idle**; ~30–60s cold start. Ephemeral local disk (never used for persistence!). |
| **Neon Free PostgreSQL** | 1 GB storage, 100 CU-hrs/mo | Scales compute to zero when idle; **no 30-day expiration** (unlike Render Free Postgres). |
| **Telegram Bot API** | Free, ~20 msg/min per channel | Cannot read arbitrary public channels without admin rights or MTProto. |
| **Gemini API Free Tier** | ~10–30 RPM, ~500–1,500 RPD (Flash) | Inputs may be used for model improvement; deterministic template fallback kicks in automatically on HTTP 429 or missing key. |
| **GitHub Actions (Private)** | 2,000 CI min/mo | Plenty for push/PR builds & tests. |

## Cold-Start Honesty

On Render's ₹0 tier:
- We do **NOT** use artificial keep-alive traffic to bypass sleep restrictions.
- Telegram webhooks may experience 30–60 second delays on first wake (Telegram retries temporary failures).
- Publishing jobs are persisted in PostgreSQL; interrupted jobs are safely marked `ambiguous` on restart to prevent duplicate posts.

## Optional Future Upgrade Path (NOT Activated)

When revenue justifies moving beyond ₹0/month:
1. Upgrade Render Web Service from `free` to **Starter** ($7/mo) for always-on instant response & zero cold starts.
2. Add a dedicated background worker service if running authorized MTProto real-time source listeners.
3. Enable Amazon Creators API once qualifying sales unlock credentials.
