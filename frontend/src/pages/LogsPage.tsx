import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

interface LogEntry {
  id: string;
  category: string;
  level: string;
  action: string;
  actor: string;
  entity_type: string | null;
  entity_id: string | null;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
}

export function LogsPage() {
  const [category, setCategory] = useState("");
  const [level, setLevel] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["logs", category, level, search, page],
    queryFn: () =>
      api.get<{ items: LogEntry[]; total: number }>(
        `/api/logs?category=${category}&level=${level}&search=${encodeURIComponent(search)}&page=${page}&page_size=40`
      ),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Activity Logs"
        subtitle="Audit trail of deal events, ASIN validation, duplicates, captions, publishing, reports, and security events. Secrets are always redacted."
      />

      <div className="card p-4 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 absolute left-3 top-2.5 text-slate-400" />
          <input className="input-field pl-9" placeholder="Search log messages..." value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        </div>
        <select className="input-field w-auto" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
          <option value="">All categories</option>
          <option value="deal_event">Deal Events</option>
          <option value="url_extract">URL Extraction</option>
          <option value="asin_validation">ASIN Validation</option>
          <option value="duplicate">Duplicates</option>
          <option value="caption">Captions</option>
          <option value="publish">Publishing</option>
          <option value="telegram">Telegram</option>
          <option value="report_import">Report Imports</option>
          <option value="integration">Integrations</option>
          <option value="admin">Admin Actions</option>
          <option value="security">Security</option>
        </select>
        <select className="input-field w-auto" value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }}>
          <option value="">All levels</option>
          <option value="info">Info</option>
          <option value="warning">Warning</option>
          <option value="error">Error</option>
        </select>
      </div>

      {isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500 border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3">Time (IST)</th>
                  <th className="p-3">Level</th>
                  <th className="p-3">Category</th>
                  <th className="p-3">Action</th>
                  <th className="p-3">Actor</th>
                  <th className="p-3">Message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {(data?.items || []).map((log) => (
                  <tr key={log.id}>
                    <td className="p-3 whitespace-nowrap text-slate-500">{formatIST(log.created_at)}</td>
                    <td className="p-3"><StatusBadge status={log.level === "info" ? "connected" : log.level === "warning" ? "pending" : "failed"} /></td>
                    <td className="p-3 font-mono">{log.category}</td>
                    <td className="p-3 font-medium">{log.action}</td>
                    <td className="p-3 text-slate-500">{log.actor}</td>
                    <td className="p-3 max-w-md">{log.message}</td>
                  </tr>
                ))}
                {(data?.items || []).length === 0 && (
                  <tr><td colSpan={6} className="p-6 text-center text-slate-500">No logs match your filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
