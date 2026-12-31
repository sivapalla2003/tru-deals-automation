import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Download, Link2, List } from "lucide-react";
import { api } from "@/lib/api";
import { copyToClipboard, formatIST } from "@/lib/format";
import type { AffiliateLinkItem } from "@/types/api";
import { AlertBanner, LoadingSkeleton, PageHeader } from "@/components/common/UI";

export function LinkGeneratorPage() {
  const qc = useQueryClient();
  const [singleInput, setSingleInput] = useState("");
  const [bulkInput, setBulkInput] = useState("");
  const [lastSingle, setLastSingle] = useState<AffiliateLinkItem | null>(null);
  const [bulkResult, setBulkResult] = useState<{ results: AffiliateLinkItem[]; errors: Array<{ input: string; error: string }> } | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const { data: historyData, isLoading } = useQuery({
    queryKey: ["link-history"],
    queryFn: () => api.get<{ items: AffiliateLinkItem[]; total: number }>("/api/links/history?page_size=25"),
  });

  const singleMut = useMutation({
    mutationFn: () => api.post<AffiliateLinkItem>("/api/links/generate", { input: singleInput.trim() }),
    onSuccess: (res) => {
      setLastSingle(res);
      setSingleInput("");
      setToast({ type: "success", message: `Canonical affiliate link generated for ASIN ${res.asin}.` });
      qc.invalidateQueries({ queryKey: ["link-history"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const bulkMut = useMutation({
    mutationFn: () =>
      api.post<{ results: AffiliateLinkItem[]; errors: Array<{ input: string; error: string }> }>("/api/links/bulk-generate", {
        inputs: bulkInput.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
      }),
    onSuccess: (res) => {
      setBulkResult(res);
      setToast({ type: "success", message: `Generated ${res.results.length} link(s); ${res.errors.length} failed.` });
      qc.invalidateQueries({ queryKey: ["link-history"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const handleCopy = async (id: string, url: string) => {
    await copyToClipboard(url);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Affiliate Link Generator"
        subtitle="Generate clean, independent Amazon India links tagged with genztrudeals-21 exactly once. Blocks unsafe redirects & non-amazon.in domains."
        actions={
          <a href="/api/links/export-csv" className="btn-secondary">
            <Download className="h-4 w-4" /> Export History CSV
          </a>
        }
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Single Link */}
        <div className="card p-5 space-y-4">
          <h2 className="font-semibold flex items-center gap-2">
            <Link2 className="h-4 w-4 text-emerald-600" /> Single Link Generation
          </h2>
          <div>
            <label className="block text-xs font-medium mb-1">Amazon India URL, Short Link (amzn.to / amzn.in), or ASIN</label>
            <input
              className="input-field"
              value={singleInput}
              onChange={(e) => setSingleInput(e.target.value)}
              placeholder="https://www.amazon.in/dp/B09XS7JWHH?tag=other-21&ref=xyz"
            />
          </div>
          <button className="btn-primary" disabled={!singleInput.trim() || singleMut.isPending} onClick={() => singleMut.mutate()}>
            {singleMut.isPending ? "Validating & Generating..." : "Generate Affiliate Link"}
          </button>

          {lastSingle && (
            <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 p-4 space-y-2 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-emerald-900 dark:text-emerald-200">ASIN: {lastSingle.asin}</span>
                <button className="btn-primary py-1 px-2.5 text-xs" onClick={() => handleCopy(lastSingle.id, lastSingle.affiliate_url)}>
                  {copiedId === lastSingle.id ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedId === lastSingle.id ? "Copied" : "Copy URL"}
                </button>
              </div>
              <code className="block break-all text-xs bg-white dark:bg-navy-950 p-2 rounded border border-emerald-200 dark:border-navy-700">
                {lastSingle.affiliate_url}
              </code>
              {lastSingle.stripped_params.length > 0 && (
                <div className="text-xs text-slate-600 dark:text-slate-300">
                  Stripped tracking params: <span className="font-mono">{lastSingle.stripped_params.join(", ")}</span>
                </div>
              )}
              <div className="text-xs text-emerald-700 dark:text-emerald-400">{lastSingle.validation_notes}</div>
            </div>
          )}
        </div>

        {/* Bulk Link */}
        <div className="card p-5 space-y-4">
          <h2 className="font-semibold flex items-center gap-2">
            <List className="h-4 w-4 text-emerald-600" /> Bulk Link Generation
          </h2>
          <div>
            <label className="block text-xs font-medium mb-1">One Amazon India URL / ASIN per line (max 100)</label>
            <textarea
              rows={5}
              className="input-field font-mono text-xs"
              value={bulkInput}
              onChange={(e) => setBulkInput(e.target.value)}
              placeholder={"B09XS7JWHH\nhttps://www.amazon.in/dp/B0B3N8W2V5?tag=old-21"}
            />
          </div>
          <button className="btn-primary" disabled={!bulkInput.trim() || bulkMut.isPending} onClick={() => bulkMut.mutate()}>
            {bulkMut.isPending ? "Processing..." : "Generate Bulk Links"}
          </button>

          {bulkResult && (
            <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
              {bulkResult.results.map((r) => (
                <div key={r.id} className="flex items-center justify-between gap-2 p-2 rounded bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800">
                  <span className="truncate font-mono">{r.affiliate_url}</span>
                  <button onClick={() => handleCopy(r.id, r.affiliate_url)} className="text-emerald-700 shrink-0 font-medium">
                    {copiedId === r.id ? "Copied" : "Copy"}
                  </button>
                </div>
              ))}
              {bulkResult.errors.map((err, i) => (
                <div key={i} className="p-2 rounded bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300">
                  <strong>{err.input}</strong>: {err.error}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* History */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">
          Recent Link History ({historyData?.total || 0})
        </div>
        {isLoading ? (
          <div className="p-4"><LoadingSkeleton rows={4} /></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 text-slate-500 uppercase border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3">ASIN</th>
                  <th className="p-3">Affiliate URL</th>
                  <th className="p-3">Tag</th>
                  <th className="p-3">Stripped Params</th>
                  <th className="p-3">Created</th>
                  <th className="p-3 text-right">Copy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {(historyData?.items || []).map((row) => (
                  <tr key={row.id}>
                    <td className="p-3 font-mono font-semibold">{row.asin}</td>
                    <td className="p-3 font-mono break-all max-w-md">{row.affiliate_url}</td>
                    <td className="p-3">{row.tracking_tag}</td>
                    <td className="p-3 text-slate-500">{row.stripped_params.join(", ") || "—"}</td>
                    <td className="p-3 whitespace-nowrap text-slate-500">{formatIST(row.created_at)}</td>
                    <td className="p-3 text-right">
                      <button className="btn-secondary py-1 px-2 text-xs" onClick={() => handleCopy(row.id, row.affiliate_url)}>
                        {copiedId === row.id ? "Copied" : "Copy"}
                      </button>
                    </td>
                  </tr>
                ))}
                {(historyData?.items || []).length === 0 && (
                  <tr>
                    <td colSpan={6} className="p-6 text-center text-slate-500">No links generated yet.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
