export interface AuthStatus {
  setup_required: boolean;
  setup_requires_token: boolean;
  authenticated: boolean;
  user: {
    id: string;
    email: string;
    full_name: string;
    last_login_at: string | null;
  } | null;
  app_name: string;
}

export interface DealItem {
  id: string;
  asin: string;
  title: string;
  category: string | null;
  marketplace: string;
  source_id: string | null;
  source_name: string;
  affiliate_url: string;
  image_url: string | null;
  image_authorized: boolean;
  verified_price: string | null;
  verified_mrp: string | null;
  verified_discount_pct: string | null;
  price_verified: boolean;
  status: string;
  caption_text: string | null;
  caption_language: string;
  caption_provider: string | null;
  telegram_message_id: string | null;
  telegram_post_url: string | null;
  error_reason: string | null;
  scheduled_for: string | null;
  discovered_at: string | null;
  approved_at: string | null;
  approved_by: string | null;
  published_at: string | null;
}

export interface AffiliateLinkItem {
  id: string;
  input_url: string;
  resolved_url: string | null;
  asin: string;
  tracking_tag: string;
  affiliate_url: string;
  stripped_params: string[];
  is_valid: boolean;
  validation_notes: string | null;
  created_by: string | null;
  created_at: string | null;
}

export interface SourceItem {
  id: string;
  name: string;
  url: string;
  handle: string | null;
  source_type: string;
  authorization_status: string;
  is_enabled: boolean;
  notes: string | null;
  last_successful_event_at: string | null;
  last_error: string | null;
  deals_discovered: number;
  deals_accepted: number;
  deals_rejected: number;
}

export interface PaymentItem {
  id: string;
  period_year: number;
  period_month: number;
  period_label: string;
  marketplace_code: string;
  gross_commission: string;
  returns_adjustments: string;
  net_earnings: string;
  carried_forward_in: string;
  tds_deducted: string;
  carried_forward_out: string;
  estimated_payout_date: string | null;
  actual_payment_date: string | null;
  actual_payment_amount: string | null;
  status: string;
  reference_note: string | null;
  updated_at: string | null;
}

export interface IntegrationItem {
  key: string;
  display_name: string;
  step_order: number;
  status: string;
  summary: string | null;
  last_checked_at: string | null;
  last_error: string | null;
  docs_url: string | null;
}

export interface ReportImportItem {
  id: string;
  filename: string;
  file_format: string;
  file_sha256: string;
  report_type: string;
  period_start: string | null;
  period_end: string | null;
  total_rows: number;
  imported_rows: number;
  duplicate_rows: number;
  error_rows: number;
  status: string;
  column_mapping: Record<string, string>;
  error_details: Array<{ row: number; error: string }>;
  imported_by: string | null;
  imported_at: string | null;
}
