import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { DATE_PRESETS, formatINR, formatNumber } from "@/lib/format";
import { AlertBanner, EmptyState, LoadingSkeleton, PageHeader, StatCard } from "@/components/common/UI";

interface AnalyticsData {
  summary: {
    has_reports: boolean;
    clicks: number | null;
    items_ordered: number | null;
    items_shipped: number | null;
    items_returned: number | null;
    gross_commission: string | null;
    return_adjustments: string | null;
    net_commission: string | null;
    conversion_rate: string | null;
    earnings_per_click: string | null;
  };
  daily_trend: Array<{
    date: string;
    clicks: number;
    orders: number;
    shipped: number;
    revenue: string;
    gross_commission: string;
    adjustments: string;
    net_commission: string;
  }>;
  by_asin: Array<{
    asin: string;
    title: string;
    category: string;
    shipped: number;
    revenue: string;
    gross_commission: string;
    adjustments: string;
    net_commission: string;
  }>;
  by_category: Array<{ category: string; shipped: number; revenue: string; net_commission: string }>;
  by_tracking_id: Array<{ tracking_tag: string; shipped: number; revenue: string; net_commission: string }>;
  monthly_comparison: Array<{ month: string; gross_commission: string; adjustments: string; net_commission: string; shipped: number }>;
  privacy_notice: string;
}

export function AnalyticsPage() {
  const [preset, setPreset] = useState("last_30_days");
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", preset],
    queryFn: () => api.get<AnalyticsData>(`/api/analytics/earnings?preset=${preset}`),
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (!data) return <AlertBanner type="error" message="Failed to load analytics." />;

  const s = data.summary;
  const chartTrend = data.daily_trend.map((d) => ({
    ...d,
    netNum: Number(d.net_commission),
    grossNum: Number(d.gross_commission),
  }));
  const chartCats = data.by_category.slice(0, 8).map((c) => ({
    ...c,
    netNum: Number(c.net_commission),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Earnings Analytics"
        subtitle="Authoritative Amazon-reported aggregate & product-level performance in INR."
        actions={
          <div className="flex items-center gap-2">
            <select className="input-field w-auto" value={preset} onChange={(e) => setPreset(e.target.value)} aria-label="Date range">
              {DATE_PRESETS.filter((p) => p.value !== "custom").map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
            <a href={`/api/reports/export-analytics-csv?preset=${preset}`} className="btn-secondary">
              <Download className="h-4 w-4" /> Export CSV
            </a>
          </div>
        }
      />

      <AlertBanner type="info" message={data.privacy_notice} />

      {!s.has_reports ? (
        <EmptyState
          title="No reports imported yet"
          description="Upload an official Amazon Associates India CSV, TSV, or XLSX report in the Report Imports page to unlock verified earnings, conversion, and product analytics. No fabricated data is ever displayed."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Gross Commission" value={formatINR(s.gross_commission)} />
            <StatCard label="Adjustments / Returns" value={formatINR(s.return_adjustments)} accent={Number(s.return_adjustments || 0) < 0 ? "rose" : "default"} />
            <StatCard label="Net Commission" value={formatINR(s.net_commission)} accent="emerald" />
            <StatCard label="Conversion / EPC" value={s.conversion_rate !== null ? `${s.conversion_rate}%` : "N/A"} sublabel={`EPC: ${s.earnings_per_click !== null ? formatINR(s.earnings_per_click) : "Not calculable"}`} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="card p-5">
              <h3 className="font-semibold mb-4">Earnings Trend (INR)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartTrend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.2} />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val: number) => formatINR(val)} />
                    <Line type="monotone" dataKey="netNum" name="Net Commission" stroke="#059669" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="grossNum" name="Gross Commission" stroke="#1b3156" strokeWidth={1.5} strokeDasharray="4 4" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5">
              <h3 className="font-semibold mb-4">Best-Performing Categories</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartCats}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.2} />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(val: number) => formatINR(val)} />
                    <Bar dataKey="netNum" name="Net Commission" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Month-over-Month & Tracking ID */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="card overflow-hidden">
              <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">Month-over-Month Summary</div>
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Month</th>
                    <th className="p-3">Shipped</th>
                    <th className="p-3">Gross</th>
                    <th className="p-3">Adj.</th>
                    <th className="p-3">Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {data.monthly_comparison.map((m) => (
                    <tr key={m.month}>
                      <td className="p-3 font-medium">{m.month}</td>
                      <td className="p-3">{formatNumber(m.shipped)}</td>
                      <td className="p-3">{formatINR(m.gross_commission)}</td>
                      <td className="p-3 text-rose-600">{formatINR(m.adjustments)}</td>
                      <td className="p-3 font-semibold text-emerald-700 dark:text-emerald-400">{formatINR(m.net_commission)}</td>
                    </tr>
                  ))}
                  {data.monthly_comparison.length === 0 && <tr><td colSpan={5} className="p-4 text-center text-slate-500">No monthly data.</td></tr>}
                </tbody>
              </table>
            </div>

            <div className="card overflow-hidden">
              <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">Tracking ID Performance</div>
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Tracking ID</th>
                    <th className="p-3">Shipped</th>
                    <th className="p-3">Revenue</th>
                    <th className="p-3">Net Commission</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {data.by_tracking_id.map((t) => (
                    <tr key={t.tracking_tag}>
                      <td className="p-3 font-mono">{t.tracking_tag}</td>
                      <td className="p-3">{formatNumber(t.shipped)}</td>
                      <td className="p-3">{formatINR(t.revenue)}</td>
                      <td className="p-3 font-semibold text-emerald-700 dark:text-emerald-400">{formatINR(t.net_commission)}</td>
                    </tr>
                  ))}
                  {data.by_tracking_id.length === 0 && <tr><td colSpan={4} className="p-4 text-center text-slate-500">No tracking ID rows.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>

          {/* ASIN-wise table */}
          <div className="card overflow-hidden">
            <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">Top Performing Products (ASIN-wise)</div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500">
                  <tr>
                    <th className="p-3">ASIN</th>
                    <th className="p-3">Product</th>
                    <th className="p-3">Category</th>
                    <th className="p-3">Shipped</th>
                    <th className="p-3">Revenue</th>
                    <th className="p-3">Gross</th>
                    <th className="p-3">Adj.</th>
                    <th className="p-3">Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {data.by_asin.map((a, idx) => (
                    <tr key={`${a.asin}-${idx}`}>
                      <td className="p-3 font-mono">{a.asin}</td>
                      <td className="p-3 max-w-xs truncate">{a.title}</td>
                      <td className="p-3">{a.category}</td>
                      <td className="p-3">{formatNumber(a.shipped)}</td>
                      <td className="p-3">{formatINR(a.revenue)}</td>
                      <td className="p-3">{formatINR(a.gross_commission)}</td>
                      <td className="p-3 text-rose-600">{formatINR(a.adjustments)}</td>
                      <td className="p-3 font-semibold text-emerald-700 dark:text-emerald-400">{formatINR(a.net_commission)}</td>
                    </tr>
                  ))}
                  {data.by_asin.length === 0 && <tr><td colSpan={8} className="p-6 text-center text-slate-500">No product-level earnings rows in selected range.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
