# Authorized MTProto Bridge Guide (English + తెలుగు)

Use this **only** when the source channel owner (e.g., `@iamprasadtech`) has explicitly given you permission, **and** cannot add `@TruDealsAutomationBot` directly to the channel.

> **Why it runs on your PC instead of Render Free:** Render's ₹0 web service sleeps after 15 minutes of inactivity and cannot host a continuous always-on MTProto listener. Running this tiny bridge locally (or via Windows Task Scheduler) forwards **only Amazon product URLs** to your live Render webhook (`https://tru-deals-automation.onrender.com/api/webhooks/telegram`), where Tru_deals generates your **`genztrudeals-21`** link, **original English + Telugu Gemini caption**, disclosure, and auto-publishes straight to **`@tru_deals`**!

## Step 1: Get Your Telegram API ID & Hash (One Time, Free)

1. Open **https://my.telegram.org** and log in with your own Telegram phone number.
2. Click **API development tools**.
3. Create an app (e.g., App title: `TruDealsBridge`, Short name: `trudeals`).
4. Copy **`api_id`** and **`api_hash`**.

## Step 2: Configure Local `.env` (Never Commit!)

Open your local `.env` file and fill:
```env
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_SOURCE_CHANNEL=@iamprasadtech
PUBLIC_BASE_URL=https://tru-deals-automation.onrender.com
TELEGRAM_WEBHOOK_SECRET=copy_exact_value_from_render_environment_tab
SOURCE_PERMISSION_CONFIRMED=true
```
*(In Render Dashboard → `tru-deals-automation` → **Environment** → reveal & copy `TELEGRAM_WEBHOOK_SECRET` into your local `.env` so the bridge passes webhook security verification.)*

## Step 3: Install & Test (Dry Run First!)

```powershell
cd C:\Users\91630\.gemini\antigravity\scratch\tru-deals-automation
backend\.venv\Scripts\python.exe -m pip install -r scripts\requirements-mtproto.txt

# 1. Dry-run preview (first login asks for your Telegram OTP in YOUR terminal only!)
backend\.venv\Scripts\python.exe scripts\mtproto_bridge.py --once --limit 5 --dry-run

# 2. Send new authorized deals live to your Render webhook -> auto-posts to @tru_deals!
backend\.venv\Scripts\python.exe scripts\mtproto_bridge.py --once --limit 5

# 3. Real-time continuous listener while your PC is on:
backend\.venv\Scripts\python.exe scripts\mtproto_bridge.py --listen
```

## Security & Compliance Notes

- `scripts/trudeals_mtproto.session` and `.env` are automatically excluded from Git by `.gitignore`. **Never share or upload `.session` files!**
- Protected content (`noforwards=True`) is automatically skipped.
- Source captions and unauthorized images are **never** copied — only raw Amazon India product URLs are forwarded so Tru_deals generates your own independent `genztrudeals-21` affiliate link and original bilingual caption.
- **తెలుగులో:** `https://my.telegram.org` నుండి `TELEGRAM_API_ID` మరియు `TELEGRAM_API_HASH` తీసుకొని మీ లోకల్ `.env` లో పెట్టండి. ఆపై Render లో ఉన్న `TELEGRAM_WEBHOOK_SECRET` ను కూడా లోకల్ `.env` లో పేస్ట్ చేసి, పైన ఉన్న `--listen` కమాండ్ రన్ చేస్తే, `@iamprasadtech` లో వచ్చే ప్రతి కొత్త Amazon లింక్ వెంటనే **మీ `genztrudeals-21` లింక్ + Gemini English/Telugu క్యాప్షన్‌తో `@tru_deals` ఛానెల్‌లో ఆటోమేటిక్‌గా పోస్ట్ అవుతుంది!**
