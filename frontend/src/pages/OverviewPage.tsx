import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  CopyX,
  IndianRupee,
  MousePointerClick,
  Package,
  RefreshCw,
  Send,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { api } from "@/lib/api";
import { DATE_PRESETS, formatINR, formatIST, formatNumber } from "@/lib/format";
import { AlertBanner, LoadingSkeleton, PageHeader, StatCard, StatusBadge } from "@/components/common/UI";

interface OverviewResponse {
  range: { preset: string; start_date: string; end_date: string; timezone: string; currency: string };
  deals: {
    total_discovered: number;
    published: number;
    pending: number;
    rejected: number;
    failed: number;
    duplicate: number;
  };
  finance: {
    has_reports: boolean;
    clicks: number | null;
    items_ordered: number | null;
    items_shipped: number | null;
    items_returned: number | null;
    cancelled_orders: number | null;
    revenue: string | null;
    gross_commission: string | null;
    return_adjustments: string | null;
    net_commission: string | null;
    estimated_unpaid_earnings: string | null;
    actual_payments_received: string | null;
    conversion_rate: string | null;
    earnings_per_click: string | null;
    last_report_sync_at: string | null;
    data_source: string;
    reporting_delay_note: string;
  };
  automation: {
    enabled: boolean;
    emergency_stop: boolean;
    posting_mode: string;
    source_permission_confirmed: boolean;
    destination_approval_confirmed: boolean;
  };
  integration_health: {
    total: number;
    counts: Record<string, number>;
    items: Array<{ key: string; display_name: string; status: string; summary: string | null }>;
  };
}

export function OverviewPage() {
  const [preset, setPreset] = useState("last_30_days");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const queryParams =
    preset === "custom" && customStart && customEnd
      ? `?preset=custom&start_date=${customStart}&end_date=${customEnd}`
      : `?preset=${preset}`;

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["overview", preset, customStart, customEnd],
    queryFn: () => api.get<OverviewResponse>(`/api/dashboard/overview${queryParams}`),
  });

  if (isLoading) {
    return (
      <div>
        <PageHeader title="Overview" subtitle="Loading dashboard metrics..." />
        <LoadingSkeleton rows={6} />
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div>
        <PageHeader title="Overview" />
        <AlertBanner
          type="error"
          message={error instanceof Error ? error.message : "Failed to load overview."}
        />
      </div>
    );
  }

  const f = data.finance;
  const noRep = f.has_reports ? "Not available" : "No reports imported";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        subtitle={`Metrics for ${data.range.start_date} to ${data.range.end_date} (${data.range.timezone})`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="input-field w-auto"
              value={preset}
              onChange={(e) => setPreset(e.target.value)}
              aria-label="Date range filter"
            >
              {DATE_PRESETS.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
            {preset === "custom" && (
              <>
                <input
                  type="date"
                  className="input-field w-auto"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                  aria-label="Custom start date"
                />
                <input
                  type="date"
                  className="input-field w-auto"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                  aria-label="Custom end date"
                />
              </>
            )}
            <button onClick={() => refetch()} className="btn-secondary">
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
        }
      />

      {/* Safety Status Banner */}
      {data.automation.emergency_stop ? (
        <AlertBanner
          type="error"
          message="EMERGENCY STOP is active. All automated and manual Telegram publishing is halted."
        />
      ) : !data.automation.destination_approval_confirmed ? (
        <AlertBanner
          type="warning"
          message="Live publishing is safely locked until you confirm Amazon approval for @tru_deals in the Integration Setup Wizard. Manual deal management, link generation, and report analytics are fully ready."
        />
      ) : null}

      {/* Deal Pipeline KPIs */}
      <section aria-labelledby="deals-heading">
        <h2 id="deals-heading" className="text-sm font-semibold text-slate-600 dark:text-slate-300 mb-3 uppercase tracking-wide">
          Deal Pipeline
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          <StatCard label="Discovered" value={formatNumber(data.deals.total_discovered)} icon={<Package className="h-4 w-4" />} />
          <StatCard label="Published" value={formatNumber(data.deals.published)} accent="emerald" icon={<Send className="h-4 w-4" />} />
          <StatCard label="Pending" value={formatNumber(data.deals.pending)} accent="amber" icon={<Clock className="h-4 w-4" />} />
          <StatCard label="Rejected" value={formatNumber(data.deals.rejected)} icon={<ShieldAlert className="h-4 w-4" />} />
          <StatCard label="Failed" value={formatNumber(data.deals.failed)} accent={data.deals.failed > 0 ? "rose" : "default"} icon={<AlertTriangle className="h-4 w-4" />} />
          <StatCard label="Duplicates Skipped" value={formatNumber(data.deals.duplicate)} icon={<CopyX className="h-4 w-4" />} />
        </div>
      </section>

      {/* Authoritative Amazon Financial Metrics */}
      <section aria-labelledby="finance-heading">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 id="finance-heading" className="text-sm font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wide">
            Amazon-Reported Performance & Earnings
          </h2>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            Source: {f.data_source} • Last sync: {formatIST(f.last_report_sync_at, "Never")}
          </span>
        </div>

        <div className="mb-3">
          <AlertBanner type="info" message={f.reporting_delay_note} />
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          <StatCard label="Clicks" value={f.has_reports ? formatNumber(f.clicks) : noRep} icon={<MousePointerClick className="h-4 w-4" />} />
          <StatCard label="Products Ordered" value={f.has_reports ? formatNumber(f.items_ordered) : noRep} />
          <StatCard label="Products Shipped" value={f.has_reports ? formatNumber(f.items_shipped) : noRep} />
          <StatCard label="Returned Products" value={f.has_reports ? formatNumber(f.items_returned) : noRep} />
          <StatCard label="Cancelled Orders" value={f.cancelled_orders !== null ? formatNumber(f.cancelled_orders) : "Not reported"} sublabel="Shown only when explicitly reported" />
          <StatCard label="Gross Commission" value={f.has_reports ? formatINR(f.gross_commission) : noRep} icon={<IndianRupee className="h-4 w-4" />} />
          <StatCard label="Return Adjustments" value={f.has_reports ? formatINR(f.return_adjustments) : noRep} accent={f.return_adjustments && Number(f.return_adjustments) < 0 ? "rose" : "default"} />
          <StatCard label="Net Commission" value={f.has_reports ? formatINR(f.net_commission) : noRep} accent="emerald" icon={<TrendingUp className="h-4 w-4" />} />
          <StatCard label="Est. Unpaid Earnings" value={f.has_reports ? formatINR(f.estimated_unpaid_earnings) : noRep} sublabel="Not a confirmed bank deposit" />
          <StatCard label="Actual Payments Paid" value={formatINR(f.actual_payments_received, "No payments recorded")} accent="emerald" />
          <StatCard label="Conversion Rate" value={f.conversion_rate !== null ? `${f.conversion_rate}%` : "Not calculable"} sublabel="Ordered / reported clicks × 100" />
          <StatCard label="Earnings Per Click" value={f.earnings_per_click !== null ? formatINR(f.earnings_per_click) : "Not calculable"} sublabel="Net commission / reported clicks" />
        </div>
      </section>

      {/* Automation & Integration Health */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-navy-900 dark:text-white">Automation Status</h3>
            <Link to="/automation" className="text-xs font-medium text-emerald-600 hover:underline flex items-center gap-1">
              Control Center <ArrowUpRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="space-y-3 text-sm">
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-navy-800">
              <span className="text-slate-600 dark:text-slate-300">Global Automation</span>
              <StatusBadge status={data.automation.enabled ? "authorized" : "disabled"} />
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-navy-800">
              <span className="text-slate-600 dark:text-slate-300">Posting Mode</span>
              <span className="font-medium capitalize">{data.automation.posting_mode.replace(/_/g, " ")}</span>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-slate-100 dark:border-navy-800">
              <span className="text-slate-600 dark:text-slate-300">Amazon Destination Approval (@tru_deals)</span>
              <StatusBadge status={data.automation.destination_approval_confirmed ? "verified" : "permission_pending"} />
            </div>
            <div className="flex justify-between items-center py-1.5">
              <span className="text-slate-600 dark:text-slate-300">Source Channel Authorization</span>
              <StatusBadge status={data.automation.source_permission_confirmed ? "authorized" : "permission_pending"} />
            </div>
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-navy-900 dark:text-white">Integration Health</h3>
            <Link to="/wizard" className="text-xs font-medium text-emerald-600 hover:underline flex items-center gap-1">
              Setup Wizard <ArrowUpRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
            {data.integration_health.items.map((item) => (
              <div key={item.key} className="flex items-center justify-between gap-3 py-1.5 border-b border-slate-100 dark:border-navy-800 last:border-0 text-sm">
                <span className="truncate flex items-center gap-2 text-slate-700 dark:text-slate-200">
                  {item.status === "verified" && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />}
                  {item.display_name}
                </span>
                <StatusBadge status={item.status} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
