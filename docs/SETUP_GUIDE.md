# Tru_deals Setup Guide (English + తెలుగు)

This guide explains how to set up **Tru_deals** step by step in simple English with Telugu explanations for important technical steps.

---

## Step 1: Create a Free Persistent PostgreSQL Database (Neon)

**Why Neon?** Render's free PostgreSQL expires after 30 days. Neon offers **1 GB permanent free storage** with no 30-day expiration.

1. Go to https://neon.tech and create a free account.
2. Click **New Project** → name it `tru-deals-db` → select **Singapore** (closest to India / Render).
3. Copy the **Connection String** (starts with `postgresql://...`).
4. Save it as `DATABASE_URL` in your local `.env` or Render Environment Variables.

> **తెలుగు వివరణ:** Render లోని ఫ్రీ డేటాబేస్ 30 రోజుల్లో తొలగించబడుతుంది. కాబట్టి డేటా ఎప్పటికీ పోకుండా ఉండటానికి **Neon** (ఉచితం, 1 GB స్టోరేజ్) లో అకౌంట్ ఓపెన్ చేసి, సింగపూర్ రీజియన్‌లో డేటాబేస్ క్రియేట్ చేయండి. అక్కడ వచ్చే `DATABASE_URL` ను మాత్రమే Render లో పెట్టండి.

---

## Step 2: Run Tru_deals Locally (Windows PowerShell)

```powershell
# 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

In a second terminal:
```powershell
# 2. Frontend
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. Create your owner account via the **First-Run Administrator Setup** screen (strong password: min 10 chars, uppercase, lowercase, digit).

> **తెలుగు వివరణ:** మొదటిసారి యాప్ ఓపెన్ చేసినప్పుడు మీ స్వంత Admin ఇమెయిల్ మరియు బలమైన పాస్‌వర్డ్ సెటప్ చేయాలి. ఇందులో డిఫాల్ట్ పాస్‌వర్డ్ ఉండదు మరియు బయటివారు అకౌంట్ క్రియేట్ చేయలేరు.

---

## Step 3: Add `@tru_deals` to Amazon Associates Central

1. Log in at https://affiliate-program.amazon.in
2. Go to **Account Settings** → **Edit Your Website and Mobile App List**.
3. Add `https://t.me/tru_deals` (ensure channel is public).
4. Once confirmed, open Tru_deals → **Integration Setup Wizard** → Step 2 → click **Confirm Approval**.

> **తెలుగు వివరణ:** లైవ్ పోస్టులు వేయడానికి ముందు మీ Telegram ఛానెల్ (`https://t.me/tru_deals`) ను Amazon Associates అకౌంట్‌లో యాడ్ చేసి అప్రూవల్ కన్ఫర్మ్ చేయాలి. అప్పటివరకు ఆటో-పోస్టింగ్ సేఫ్టీ కోసం ఆఫ్‌లోనే ఉంటుంది.

---

## Step 4: Create a Telegram Bot & Add to `@tru_deals`

1. Open Telegram → search **@BotFather** → send `/newbot`.
2. Copy the bot token (`123456:ABC...`). Put it into `TELEGRAM_BOT_TOKEN` in Render/env (NEVER commit to GitHub!).
3. Open `@tru_deals` → **Administrators** → **Add Administrator** → select your bot → enable **Post Messages**.
4. In Tru_deals → **Integration Setup Wizard** → Step 5 → click **Test Connection**.

> **తెలుగు వివరణ:** `@BotFather` ద్వారా కొత్త బాట్ క్రియేట్ చేసి, దానిని `@tru_deals` ఛానెల్‌లో **Admin** గా యాడ్ చేసి **Post Messages** పర్మిషన్ ఇవ్వండి. బాట్ టోకెన్‌ను ఎప్పుడూ GitHub లో పెట్టకండి, కేవలం Render Environment Variables లో మాత్రమే సేవ్ చేయండి.

---

## Step 5: Optional Free Gemini API Key (For AI Bilingual Captions)

1. Go to https://aistudio.google.com/ → **Get API Key**.
2. Save as `GEMINI_API_KEY` in Render/env.
3. If skipped, Tru_deals automatically uses the built-in English + Telugu template caption!

> **తెలుగు వివరణ:** Gemini API కీ ఆప్షనల్ మాత్రమే. కీ ఇవ్వకపోయినా లేదా ఫ్రీ లిమిట్ అయిపోయినా, Tru_deals దానంతట అదే ఇంగ్లీష్ + తెలుగు టెంప్లేట్ క్యాప్షన్లను తయారు చేస్తుంది.

---

## Step 6: Source Channel Permission (`@iamprasadtech`)

- `@iamprasadtech` is **DISABLED (`permission_pending`)** by default.
- Ask the channel owner for explicit permission before enabling automated monitoring.
- Until then, use **Deals Management → Add Deal Manually** to submit Amazon India URLs or ASINs immediately.

> **తెలుగు వివరణ:** వేరే ఛానెల్ అనుమతి లేకుండా కంటెంట్ కాపీ చేయడం నిబంధనలకు విరుద్ధం. అనుమతి లభించిన తర్వాత మాత్రమే **Source Management** లో `Authorized` అని మార్చండి.

---

## Step 7: Create Private GitHub Repo & Deploy to Render

See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for exact GitHub & Render steps.
