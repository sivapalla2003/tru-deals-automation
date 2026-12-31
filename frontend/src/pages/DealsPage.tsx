import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  Check,
  Copy,
  Edit3,
  ExternalLink,
  Plus,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { copyToClipboard, formatINR, formatIST } from "@/lib/format";
import type { DealItem } from "@/types/api";
import { AlertBanner, ConfirmDialog, EmptyState, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

export function DealsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState("discovered_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string[]>([]);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [editDeal, setEditDeal] = useState<DealItem | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<DealItem | null>(null);
  const [scheduleDeal, setScheduleDeal] = useState<DealItem | null>(null);
  const [scheduleTime, setScheduleTime] = useState("");

  // Add deal form state
  const [newUrl, setNewUrl] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [newMrp, setNewMrp] = useState("");
  const [newImg, setNewImg] = useState("");
  const [newImgAuth, setNewImgAuth] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["deals", search, statusFilter, sortBy, sortDir, page],
    queryFn: () =>
      api.get<{ items: DealItem[]; total: number; page: number; page_size: number }>(
        `/api/deals?search=${encodeURIComponent(search)}&status=${statusFilter}&sort_by=${sortBy}&sort_dir=${sortDir}&page=${page}&page_size=20`
      ),
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["deals"] });
    qc.invalidateQueries({ queryKey: ["overview"] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      api.post<DealItem>("/api/deals", {
        url_or_asin: newUrl.trim(),
        title: newTitle.trim() || undefined,
        category: newCategory.trim() || undefined,
        verified_price: newPrice ? Number(newPrice) : undefined,
        verified_mrp: newMrp ? Number(newMrp) : undefined,
        image_url: newImg.trim() || undefined,
        image_authorized: newImgAuth,
      }),
    onSuccess: () => {
      setAddOpen(false);
      setNewUrl(""); setNewTitle(""); setNewCategory(""); setNewPrice(""); setNewMrp(""); setNewImg(""); setNewImgAuth(false);
      setToast({ type: "success", message: "Deal created with bilingual caption & affiliate link." });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: string }) => api.post(`/api/deals/${id}/${action}`),
    onSuccess: (_res, vars) => {
      setToast({ type: "success", message: `Action '${vars.action}' completed.` });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const updateMutation = useMutation({
    mutationFn: (d: DealItem) =>
      api.patch(`/api/deals/${d.id}`, {
        title: d.title,
        category: d.category,
        caption_text: d.caption_text,
      }),
    onSuccess: () => {
      setEditDeal(null);
      setToast({ type: "success", message: "Draft deal updated." });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const regenCaptionMutation = useMutation({
    mutationFn: (id: string) => api.post<{ deal: DealItem; provider: string }>(`/api/deals/${id}/regenerate-caption`),
    onSuccess: (res) => {
      setEditDeal(res.deal);
      setToast({ type: "success", message: `Caption regenerated via ${res.provider}.` });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const bulkMutation = useMutation({
    mutationFn: (action: string) => api.post("/api/deals/bulk-action", { deal_ids: selected, action }),
    onSuccess: (_res, action) => {
      setSelected([]);
      setToast({ type: "success", message: `Bulk '${action}' applied.` });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const toggleSelect = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const items = data?.items || [];
  const totalPages = Math.max(1, Math.ceil((data?.total || 0) / 20));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Deals Management"
        subtitle="Manage discovered & manually added Amazon India deals, drafts, approvals, and Telegram posts."
        actions={
          <button className="btn-primary" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" /> Add Deal Manually
          </button>
        }
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      {/* Filters Toolbar */}
      <div className="card p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 absolute left-3 top-2.5 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search by title, ASIN, or category..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
        <select
          className="input-field w-auto"
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          aria-label="Filter by status"
        >
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="scheduled">Scheduled</option>
          <option value="published">Published</option>
          <option value="rejected">Rejected</option>
          <option value="failed">Failed</option>
          <option value="duplicate">Duplicate</option>
          <option value="archived">Archived</option>
        </select>
        <select
          className="input-field w-auto"
          value={`${sortBy}:${sortDir}`}
          onChange={(e) => {
            const [b, d] = e.target.value.split(":");
            setSortBy(b);
            setSortDir(d as "asc" | "desc");
          }}
          aria-label="Sort deals"
        >
          <option value="discovered_at:desc">Newest first</option>
          <option value="discovered_at:asc">Oldest first</option>
          <option value="verified_price:asc">Price: low to high</option>
          <option value="verified_price:desc">Price: high to low</option>
          <option value="title:asc">Title A–Z</option>
        </select>

        {selected.length > 0 && (
          <div className="flex items-center gap-2 ml-auto">
            <span className="text-xs font-medium text-slate-500">{selected.length} selected</span>
            <button className="btn-secondary text-xs py-1.5" onClick={() => bulkMutation.mutate("approve")}>Approve</button>
            <button className="btn-secondary text-xs py-1.5" onClick={() => bulkMutation.mutate("reject")}>Reject</button>
            <button className="btn-secondary text-xs py-1.5" onClick={() => bulkMutation.mutate("archive")}>Archive</button>
          </div>
        )}
      </div>

      {/* Table */}
      {isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No deals found"
          description="Submit an Amazon India product URL or ASIN manually to generate a compliant affiliate link and bilingual caption."
          action={
            <button className="btn-primary" onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" /> Add First Deal
            </button>
          }
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 text-xs uppercase text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3 w-8">
                    <input
                      type="checkbox"
                      checked={selected.length === items.length && items.length > 0}
                      onChange={(e) => setSelected(e.target.checked ? items.map((i) => i.id) : [])}
                      aria-label="Select all deals"
                    />
                  </th>
                  <th className="p-3">Product</th>
                  <th className="p-3">ASIN</th>
                  <th className="p-3">Source</th>
                  <th className="p-3">Verified Price</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Discovered / Published</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {items.map((deal) => (
                  <tr key={deal.id} className="hover:bg-slate-50/70 dark:hover:bg-navy-800/40">
                    <td className="p-3">
                      <input
                        type="checkbox"
                        checked={selected.includes(deal.id)}
                        onChange={() => toggleSelect(deal.id)}
                        aria-label={`Select ${deal.asin}`}
                      />
                    </td>
                    <td className="p-3 max-w-xs">
                      <div className="flex items-center gap-3">
                        {deal.image_url ? (
                          <img src={deal.image_url} alt="" className="h-10 w-10 rounded object-cover border border-slate-200 dark:border-navy-700 shrink-0" />
                        ) : (
                          <div className="h-10 w-10 rounded bg-slate-100 dark:bg-navy-800 flex items-center justify-center text-[10px] font-bold text-slate-400 shrink-0">
                            NO IMG
                          </div>
                        )}
                        <div className="min-w-0">
                          <div className="font-medium text-navy-900 dark:text-white truncate">{deal.title}</div>
                          <div className="text-xs text-slate-500">{deal.category || "Uncategorized"} • {deal.marketplace}</div>
                          {deal.error_reason && (
                            <div className="text-xs text-rose-600 dark:text-rose-400 truncate mt-0.5" title={deal.error_reason}>
                              {deal.error_reason}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="p-3 font-mono text-xs">{deal.asin}</td>
                    <td className="p-3 text-xs text-slate-600 dark:text-slate-300">{deal.source_name}</td>
                    <td className="p-3 text-xs">
                      {deal.price_verified && deal.verified_price ? (
                        <div>
                          <div className="font-semibold">{formatINR(deal.verified_price)}</div>
                          {deal.verified_discount_pct && Number(deal.verified_discount_pct) > 0 && (
                            <div className="text-emerald-600">{deal.verified_discount_pct}% off</div>
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-400">Not verified</span>
                      )}
                    </td>
                    <td className="p-3">
                      <StatusBadge status={deal.status} />
                      {deal.telegram_message_id && (
                        <div className="text-[11px] text-slate-400 mt-1">TG #{deal.telegram_message_id}</div>
                      )}
                    </td>
                    <td className="p-3 text-xs text-slate-500 whitespace-nowrap">
                      <div>Disc: {formatIST(deal.discovered_at)}</div>
                      {deal.published_at && <div className="text-emerald-600">Pub: {formatIST(deal.published_at)}</div>}
                    </td>
                    <td className="p-3">
                      <div className="flex items-center justify-end gap-1 flex-wrap">
                        <button className="p-1.5 rounded hover:bg-slate-200 dark:hover:bg-navy-700" title="Edit draft & caption" onClick={() => setEditDeal(deal)}>
                          <Edit3 className="h-4 w-4" />
                        </button>
                        <button
                          className="p-1.5 rounded hover:bg-slate-200 dark:hover:bg-navy-700"
                          title="Copy affiliate link"
                          onClick={async () => {
                            await copyToClipboard(deal.affiliate_url);
                            setToast({ type: "success", message: "Affiliate link copied!" });
                          }}
                        >
                          <Copy className="h-4 w-4" />
                        </button>
                        {deal.status === "pending" && (
                          <>
                            <button className="p-1.5 rounded text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-950/40" title="Approve" onClick={() => actionMutation.mutate({ id: deal.id, action: "approve" })}>
                              <Check className="h-4 w-4" />
                            </button>
                            <button className="p-1.5 rounded text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40" title="Reject" onClick={() => actionMutation.mutate({ id: deal.id, action: "reject" })}>
                              <X className="h-4 w-4" />
                            </button>
                          </>
                        )}
                        {["pending", "approved", "scheduled"].includes(deal.status) && (
                          <button className="p-1.5 rounded text-sky-600 hover:bg-sky-50 dark:hover:bg-sky-950/40" title="Publish now" onClick={() => actionMutation.mutate({ id: deal.id, action: "publish" })}>
                            <Send className="h-4 w-4" />
                          </button>
                        )}
                        {["pending", "approved"].includes(deal.status) && (
                          <button className="p-1.5 rounded text-indigo-600 hover:bg-indigo-50" title="Schedule" onClick={() => setScheduleDeal(deal)}>
                            <RefreshCw className="h-4 w-4" />
                          </button>
                        )}
                        {deal.status === "failed" && (
                          <button className="p-1.5 rounded text-amber-600 hover:bg-amber-50" title="Retry publish" onClick={() => actionMutation.mutate({ id: deal.id, action: "retry" })}>
                            <RefreshCw className="h-4 w-4" />
                          </button>
                        )}
                        {deal.telegram_post_url && (
                          <a href={deal.telegram_post_url} target="_blank" rel="noreferrer" className="p-1.5 rounded text-emerald-600 hover:bg-emerald-50" title="View Telegram post">
                            <ExternalLink className="h-4 w-4" />
                          </a>
                        )}
                        <button className="p-1.5 rounded text-slate-500 hover:bg-slate-200 dark:hover:bg-navy-700" title="Archive" onClick={() => setArchiveTarget(deal)}>
                          <Archive className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 border-t border-slate-200 dark:border-navy-800 flex items-center justify-between text-xs text-slate-500">
            <span>Total: {data?.total || 0} deals</span>
            <div className="flex items-center gap-2">
              <button className="btn-secondary py-1 px-2.5 text-xs" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</button>
              <span>Page {page} of {totalPages}</span>
              <button className="btn-secondary py-1 px-2.5 text-xs" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
            </div>
          </div>
        </div>
      )}

      {/* Add Manual Deal Modal */}
      {addOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-lg w-full p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold">Add Deal Manually</h3>
            <p className="text-xs text-slate-500">
              Only supply verified product details and authorized image URLs. If price is omitted, the caption omits it cleanly.
            </p>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium mb-1">Amazon India URL, Short Link, or ASIN *</label>
                <input className="input-field" value={newUrl} onChange={(e) => setNewUrl(e.target.value)} placeholder="https://www.amazon.in/dp/B09XS7JWHH or B09XS7JWHH" />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Verified Product Title</label>
                <input className="input-field" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="Sony WH-1000XM4 Wireless Headphones" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium mb-1">Category</label>
                  <input className="input-field" value={newCategory} onChange={(e) => setNewCategory(e.target.value)} placeholder="Electronics" />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Verified Price (INR)</label>
                  <input type="number" step="0.01" className="input-field" value={newPrice} onChange={(e) => setNewPrice(e.target.value)} placeholder="Optional" />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Verified MRP (INR, optional)</label>
                <input type="number" step="0.01" className="input-field" value={newMrp} onChange={(e) => setNewMrp(e.target.value)} placeholder="Used to compute exact discount %" />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Authorized Image URL (optional)</label>
                <input className="input-field" value={newImg} onChange={(e) => setNewImg(e.target.value)} placeholder="https://..." />
                <label className="mt-2 flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                  <input type="checkbox" checked={newImgAuth} onChange={(e) => setNewImgAuth(e.target.checked)} />
                  I confirm I have usage rights for this product image.
                </label>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-secondary" onClick={() => setAddOpen(false)}>Cancel</button>
              <button className="btn-primary" disabled={!newUrl.trim() || createMutation.isPending} onClick={() => createMutation.mutate()}>
                {createMutation.isPending ? "Creating..." : "Create Deal"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Edit Draft Modal */}
      {editDeal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-2xl w-full p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold">Edit Draft — {editDeal.asin}</h3>
              <button className="btn-secondary text-xs py-1.5" onClick={() => regenCaptionMutation.mutate(editDeal.id)} disabled={regenCaptionMutation.isPending}>
                <Sparkles className="h-3.5 w-3.5" /> Regenerate Bilingual Caption
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium mb-1">Title</label>
                <input className="input-field" value={editDeal.title} onChange={(e) => setEditDeal({ ...editDeal, title: e.target.value })} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Category</label>
                <input className="input-field" value={editDeal.category || ""} onChange={(e) => setEditDeal({ ...editDeal, category: e.target.value })} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Telegram Caption (English + Telugu • provider: {editDeal.caption_provider || "template"})</label>
                <textarea rows={10} className="input-field font-sans" value={editDeal.caption_text || ""} onChange={(e) => setEditDeal({ ...editDeal, caption_text: e.target.value })} />
              </div>
              <div className="text-xs text-slate-500">
                Affiliate URL: <code className="break-all">{editDeal.affiliate_url}</code>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setEditDeal(null)}>Cancel</button>
              <button className="btn-primary" onClick={() => updateMutation.mutate(editDeal)} disabled={updateMutation.isPending}>Save Changes</button>
            </div>
          </div>
        </div>
      )}

      {/* Schedule Modal */}
      {scheduleDeal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-sm w-full p-6 space-y-4">
            <h3 className="text-lg font-semibold">Schedule {scheduleDeal.asin}</h3>
            <input type="datetime-local" className="input-field" value={scheduleTime} onChange={(e) => setScheduleTime(e.target.value)} />
            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setScheduleDeal(null)}>Cancel</button>
              <button
                className="btn-primary"
                disabled={!scheduleTime}
                onClick={async () => {
                  try {
                    await api.post(`/api/deals/${scheduleDeal.id}/schedule`, { scheduled_for: new Date(scheduleTime).toISOString() });
                    setScheduleDeal(null);
                    setToast({ type: "success", message: "Deal scheduled." });
                    invalidate();
                  } catch (e) {
                    setToast({ type: "error", message: e instanceof Error ? e.message : "Failed to schedule." });
                  }
                }}
              >
                Schedule
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={archiveTarget !== null}
        title="Archive deal?"
        description={`Archive ASIN ${archiveTarget?.asin}? Archived deals stay in history and can still be audited.`}
        confirmLabel="Archive"
        onCancel={() => setArchiveTarget(null)}
        onConfirm={() => {
          if (archiveTarget) actionMutation.mutate({ id: archiveTarget.id, action: "archive" });
          setArchiveTarget(null);
        }}
      />
    </div>
  );
}
