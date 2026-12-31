# Amazon Report Import Guide

## Supported Formats & Report Types

Upload official files downloaded from **Amazon.in Associates Central → Reports** (`.csv`, `.tsv`, `.txt`, `.xlsx`, max 10 MB):

1. **Earnings Report (Shipped/Dispatched Items)** — Authoritative revenue, shipped quantities, gross commission, adjustments, net commission.
2. **Orders Report** — Clicks, direct & indirect items ordered, optional cancelled items.
3. **Daily Trends Report** — Day-by-day aggregate clicks, orders, shipped items, revenue, earnings.
4. **Tracking ID Summary** — Performance segmented by tracking ID (`genztrudeals-21`).
5. **Returns & Adjustments** — Signed negative clawbacks (never subtracted twice when already reflected in earnings).
6. **Payment History** — Monthly statements, TDS deductions, carried-forward balances, actual payment amounts/dates.

## Deduplication & Anti-Double-Counting Guarantees

- **File SHA-256 hash:** Uploading the exact same file twice is automatically blocked (unless safe reprocessing is explicitly toggled).
- **Row fingerprinting:** Overlapping report periods skip already-imported rows and ingest only new rows.
- **Zero double subtraction:** Net commission is computed as `gross + signed_adjustments`, and standalone return rows flagged `already_reflected_in_earnings=True` are excluded from further subtraction.
- **Provenance:** Every imported row links back to its `report_imports` record and stores a `report_source_records` snapshot.

## Financial Formulas

- `Net commission = Gross commission + signed adjustments`
- `Conversion rate = (Ordered items / Reported clicks) × 100` (`N/A` if clicks = 0)
- `Earnings per click = Net commission / Reported clicks` (`N/A` if clicks = 0)

## Payout Rules (Amazon India)

- Minimum NEFT payout threshold: **₹1,000** (balances below roll over automatically).
- Cheque threshold: **₹2,500**.
- Schedule: **~60 days** after the end of the calendar month in which items shipped.
- Tax: Subject to applicable TDS/withholding rules in India.
