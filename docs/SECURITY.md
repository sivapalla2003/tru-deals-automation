# Security Architecture & Checklist

## Implemented Controls

- **Authentication:** Single-owner admin account created via First-Run Setup (`/api/auth/setup`). Public registration is permanently disabled after first admin creation. No hardcoded default password.
- **Password Hashing:** Argon2id (`argon2-cffi`, time_cost=2, memory=64 MiB, parallelism=2).
- **Session Handling:** DB-backed revocable sessions with random 384-bit tokens hashed (SHA-256) in DB. Delivered via `HttpOnly`, `SameSite=Lax`, `Secure` (production) cookies.
- **CSRF Protection:** Synchronizer token (`X-CSRF-Token` header echoed from JS-readable cookie) verified via constant-time `hmac.compare_digest` on all `POST`/`PUT`/`PATCH`/`DELETE` routes.
- **Rate Limiting:** Sliding-window rate limiting on `/api/auth/login` and `/api/auth/setup`.
- **SSRF & Redirect Protection:** Strict `http`/`https` scheme allowlist, raw IP blocking, private/loopback/link-local/metadata IP blocking (IPv4 & IPv6), DNS verification, max redirect hops (5), and strict domain allowlist (`amazon.in`, `www.amazon.in`, `m.amazon.in`, `smile.amazon.in`, `amzn.to`, `amzn.in`, `a.co`, `link.amazon.in`).
- **Webhook Security:** Telegram webhooks verified via `X-Telegram-Bot-Api-Secret-Token` with constant-time comparison.
- **Prompt Injection Defense:** External titles/messages are sanitized and wrapped inside `<product_data>` inert tags; mandatory disclosures and affiliate URLs are enforced post-generation.
- **Secret Redaction:** `secrets.py` scrubs Telegram bot tokens, Bearer tokens, Gemini API keys, and DB passwords from audit logs, notifications, and error messages.
- **Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` (production).
- **SQL Injection & XSS:** Parameterized SQLAlchemy ORM queries; React escapes all rendered text (no `dangerouslySetInnerHTML`).
- **File Uploads:** Extension allowlist (`.csv`, `.tsv`, `.txt`, `.xlsx`, `.xls`), 10 MB cap, SHA-256 hash deduplication.
- **Secrets Hygiene:** `.env`, `*.session`, `*.key`, `*.pem`, `*.db` excluded via `.gitignore`; Gitleaks runs in GitHub Actions CI.
