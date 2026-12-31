# Amazon Associates India & Creators API Setup

Official portal: https://affiliate-program.amazon.in

## 1. Confirm Destination Channel Eligibility

- List `https://t.me/tru_deals` in Associates Central → **Account Settings → Website & Mobile App List**.
- Ensure the channel is **public** and displays the required disclosure:
  > `As an Amazon Associate I earn from qualifying purchases.`
- Confirm approval inside Tru_deals → **Integration Setup Wizard → Step 2**.

## 2. Amazon Tracking ID

- Preconfigured primary tag: **`genztrudeals-21`**
- All generated links follow canonical format:
  `https://www.amazon.in/dp/<ASIN>?tag=genztrudeals-21`
- Existing third-party tags and tracking params are stripped so `tag` appears **exactly once**.

## 3. Amazon Creators API (Optional — Replaces Retired PA-API 5.0)

> **Note:** Legacy PA-API 5.0 (AWS Access Key / SigV4) is retired. Do not use AWS IAM keys.

When your account meets eligibility inside Associates Central:
1. Go to **Tools → Creators API** → **Create Application** → **Create Credential**.
2. Copy **Credential ID**, **Credential Secret**, and note the **Version** (`3.2` LwA recommended for India, or `2.2` legacy Cognito).
3. Add them to Render / `.env`:
   - `AMAZON_CREATORS_API_CREDENTIAL_ID`
   - `AMAZON_CREATORS_API_CREDENTIAL_SECRET`
   - `AMAZON_CREATORS_API_VERSION=3.2`
4. Tru_deals automatically caches the 1-hour OAuth 2.0 Bearer token and calls `https://creatorsapi.amazon/catalog/v1/getItems` with `x-marketplace: www.amazon.in`.

Without Creators API credentials, Tru_deals works smoothly using manual owner-supplied product details and text-only or authorized-image posts.
