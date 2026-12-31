import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";
import type { ReportImportItem } from "@/types/api";
import { AlertBanner, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

interface PreviewData {
  filename: string;
  file_format: string;
  already_imported: boolean;
  detected_report_type: string;
  headers: string[];
  suggested_mapping: Record<string, string>;
  total_rows: number;
  sample_rows: Array<Record<string, string>>;
  warnings: string[];
}

export function ReportsPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [reportType, setReportType] = useState("earnings");
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [allowReprocess, setAllowReprocess] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error" | "warning"; message: string } | null>(null);

  const { data: history, isLoading } = useQuery({
    queryKey: ["report-history"],
    queryFn: () => api.get<{ items: ReportImportItem[] }>("/api/reports/history"),
  });

  const previewMut = useMutation({
    mutationFn: async (selectedFile: File) => {
      const fd = new FormData();
      fd.append("file", selectedFile);
      return api.post<PreviewData>("/api/reports/preview", fd);
    },
    onSuccess: (res) => {
      setPreview(res);
      setReportType(res.detected_report_type);
      setMapping(res.suggested_mapping);
      if (res.warnings.length > 0) setToast({ type: "warning", message: res.warnings.join(" ") });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const importMut = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a file first.");
      const fd = new FormData();
      fd.append("file", file);
      fd.append("report_type", reportType);
      fd.append("column_mapping_json", JSON.stringify(mapping));
      fd.append("allow_reprocess", String(allowReprocess));
      return api.post<ReportImportItem>("/api/reports/import", fd);
    },
    onSuccess: (res) => {
      setPreview(null);
      setFile(null);
      setAllowReprocess(false);
      setToast({
        type: "success",
        message: `Imported ${res.imported_rows} row(s), skipped ${res.duplicate_rows} duplicate(s), ${res.error_rows} error(s).`,
      });
      qc.invalidateQueries({ queryKey: ["report-history"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      qc.invalidateQueries({ queryKey: ["analytics"] });
      qc.invalidateQueries({ queryKey: ["wizard"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Amazon Report Import Center"
        subtitle="Upload official Amazon Associates India CSV, TSV, or XLSX reports. Deduplicates overlapping periods using SHA-256 & row fingerprints."
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      <div className="card p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
          <label className="flex-1 flex flex-col items-center justify-center border-2 border-dashed border-slate-300 dark:border-navy-700 rounded-xl p-6 cursor-pointer hover:border-emerald-500 transition-colors">
            <Upload className="h-8 w-8 text-emerald-600 mb-2" />
            <span className="text-sm font-medium">{file ? file.name : "Select CSV, TSV, TXT, or XLSX report (max 10 MB)"}</span>
            <span className="text-xs text-slate-500 mt-1">Earnings, Orders, Daily Trends, Tracking ID, Returns, or Payment History</span>
            <input
              type="file"
              accept=".csv,.tsv,.txt,.xlsx,.xls"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) {
                  setFile(f);
                  previewMut.mutate(f);
                }
              }}
            />
          </label>
        </div>

        {preview && (
          <div className="space-y-4 pt-2 border-t border-slate-200 dark:border-navy-800">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm">
                <strong>Preview:</strong> {preview.filename} ({preview.file_format.toUpperCase()}, {preview.total_rows} rows)
              </div>
              <select className="input-field w-auto" value={reportType} onChange={(e) => setReportType(e.target.value)} aria-label="Report type">
                <option value="earnings">Earnings Report (Shipped)</option>
                <option value="orders">Orders Report (Clicks & Cart)</option>
                <option value="daily_trends">Daily Trends Report</option>
                <option value="tracking_id">Tracking ID Report</option>
                <option value="returns">Returns & Adjustments</option>
                <option value="payments">Payment History</option>
              </select>
            </div>

            {preview.already_imported && (
              <label className="flex items-center gap-2 text-xs text-amber-700 dark:text-amber-300">
                <input type="checkbox" checked={allowReprocess} onChange={(e) => setAllowReprocess(e.target.checked)} />
                This exact file was imported before. Allow safe reprocessing?
              </label>
            )}

            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
              {Object.entries(mapping).map(([canon, col]) => (
                <div key={canon} className="p-2 rounded bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800">
                  <div className="font-semibold text-emerald-700 dark:text-emerald-400">{canon}</div>
                  <select
                    className="mt-1 w-full bg-transparent text-xs outline-none"
                    value={col}
                    onChange={(e) => setMapping({ ...mapping, [canon]: e.target.value })}
                  >
                    <option value="">(Skip)</option>
                    {preview.headers.map((h) => (
                      <option key={h} value={h}>{h}</option>
                    ))}
                  </select>
                </div>
              ))}
            </div>

            <div className="overflow-x-auto max-h-56 border border-slate-200 dark:border-navy-800 rounded-lg">
              <table className="w-full text-[11px] text-left">
                <thead className="bg-slate-50 dark:bg-navy-950 sticky top-0">
                  <tr>
                    {preview.headers.map((h) => <th key={h} className="p-2 whitespace-nowrap">{h}</th>)}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                  {preview.sample_rows.map((r, i) => (
                    <tr key={i}>
                      {preview.headers.map((h) => <td key={h} className="p-2 whitespace-nowrap">{r[h]}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => { setPreview(null); setFile(null); }}>Cancel</button>
              <button className="btn-primary" disabled={importMut.isPending} onClick={() => importMut.mutate()}>
                <FileSpreadsheet className="h-4 w-4" />
                {importMut.isPending ? "Importing..." : `Import ${preview.total_rows} Rows`}
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">Import History</div>
        {isLoading ? (
          <div className="p-4"><LoadingSkeleton rows={3} /></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500 border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3">File</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Period</th>
                  <th className="p-3">Imported / Dup / Err</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Imported At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {(history?.items || []).map((r) => (
                  <tr key={r.id}>
                    <td className="p-3 font-medium">{r.filename} <span className="text-slate-400">({r.file_format})</span></td>
                    <td className="p-3 capitalize">{r.report_type.replace(/_/g, " ")}</td>
                    <td className="p-3">{r.period_start || "—"} → {r.period_end || "—"}</td>
                    <td className="p-3">{r.imported_rows} / {r.duplicate_rows} / {r.error_rows}</td>
                    <td className="p-3"><StatusBadge status={r.status} /></td>
                    <td className="p-3 text-slate-500">{formatIST(r.imported_at)}</td>
                  </tr>
                ))}
                {(history?.items || []).length === 0 && (
                  <tr><td colSpan={6} className="p-6 text-center text-slate-500">No reports imported yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
