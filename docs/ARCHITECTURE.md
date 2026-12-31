# Tru_deals Architecture

## Overview

Tru_deals uses a **single deployable web service** architecture optimized for the **₹0/month** free tier:

```mermaid
flowchart LR
  User["Owner Browser (React + TS + Tailwind)"] -->|HTTPS + HTTP-only Cookie + CSRF| FastAPI["FastAPI Backend (Render Free Web Service)"]
  TG["Telegram Bot API Webhook"] -->|HTTPS + X-Telegram-Bot-Api-Secret-Token| FastAPI
  FastAPI --> DB["Neon Free PostgreSQL (24+ Normalized Tables)"]
  FastAPI --> LinkGen["Amazon.in Link Generator + SSRF Guard"]
  FastAPI --> Creators["Amazon Creators API (OAuth 2.0 v3.2)"]
  FastAPI --> Gemini["Gemini API (Optional) + Bilingual Template"]
  FastAPI --> TGBot["Telegram Bot API (sendMessage / sendPhoto)"]
  FastAPI --> Importer["Report Importer (CSV/TSV/XLSX + SHA-256)"]
```

## Key Architectural Decisions

1. **Single Docker Service:** React SPA builds into static assets served directly by FastAPI (`/assets/*` and SPA fallback `index.html`), eliminating separate frontend hosting costs and CORS complexity in production.
2. **Normalized PostgreSQL Schema (25 Tables):** `admin_users`, `admin_sessions`, `app_settings`, `marketplaces`, `affiliate_tracking_ids`, `source_channels`, `source_permissions`, `destination_channels`, `incoming_events`, `products`, `deals`, `affiliate_links`, `generated_captions`, `publishing_jobs`, `published_messages`, `report_imports`, `report_source_records`, `orders_data`, `earnings_data`, `returns_adjustments`, `daily_metrics`, `payment_records`, `integration_statuses`, `audit_logs`, `notification_records`.
3. **Decimal Money Everywhere:** `Numeric(14, 2)` in SQL + Python `Decimal` in services. Zero floating-point arithmetic for INR values.
4. **Timezone Discipline:** UTC stored internally (`DateTime(timezone=True)`), converted to `Asia/Kolkata` (`IST`) for dashboard display, daily limits, and quiet hours.
5. **Marketplace Abstraction:** `MarketplaceProvider` ABC isolates Amazon India rules so Flipkart and future networks can plug in cleanly without ever sharing Amazon tracking tags.
6. **Fail-Closed Safety Gates:** Source authorization, destination approval, global automation toggle, and Emergency Stop are all enforced server-side before any Telegram publish call.
