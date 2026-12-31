import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";
import type { SourceItem } from "@/types/api";
import { AlertBanner, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

export function SourcesPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [handle, setHandle] = useState("");
  const [authModal, setAuthModal] = useState<SourceItem | null>(null);
  const [evidence, setEvidence] = useState("");
  const [authNote, setAuthNote] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["sources"],
    queryFn: () => api.get<{ items: SourceItem[] }>("/api/sources"),
  });

  const addMut = useMutation({
    mutationFn: () => api.post("/api/sources", { name, url, handle: handle || undefined }),
    onSuccess: () => {
      setAddOpen(false);
      setName(""); setUrl(""); setHandle("");
      setToast({ type: "success", message: "Source added with status 'Permission pending' (disabled)." });
      qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const authMut = useMutation({
    mutationFn: ({ id, status, enabled }: { id: string; status: string; enabled: boolean }) =>
      api.patch(`/api/sources/${id}`, {
        authorization_status: status,
        is_enabled: enabled,
        evidence_reference: evidence || undefined,
        note: authNote || undefined,
      }),
    onSuccess: () => {
      setAuthModal(null); setEvidence(""); setAuthNote("");
      setToast({ type: "success", message: "Source authorization updated." });
      qc.invalidateQueries({ queryKey: ["sources"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Source Management"
        subtitle="Third-party Telegram channels remain disabled until explicit permission from the source owner is confirmed."
        actions={
          <button className="btn-primary" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" /> Add Source
          </button>
        }
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      <AlertBanner
        type="info"
        message="Manual URL submission is always authorized as an immediate fallback. Do NOT enable any external Telegram channel without written permission from its owner and compliant API access."
      />

      {isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3">Source</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Authorization</th>
                  <th className="p-3">State</th>
                  <th className="p-3">Discovered / Accepted / Rejected</th>
                  <th className="p-3">Last Event</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {(data?.items || []).map((s) => (
                  <tr key={s.id}>
                    <td className="p-3">
                      <div className="font-semibold text-navy-900 dark:text-white">{s.name}</div>
                      <div className="text-xs text-slate-500 break-all">{s.url}</div>
                    </td>
                    <td className="p-3 text-xs capitalize">{s.source_type.replace(/_/g, " ")}</td>
                    <td className="p-3"><StatusBadge status={s.authorization_status} /></td>
                    <td className="p-3"><StatusBadge status={s.is_enabled ? "authorized" : "disabled"} /></td>
                    <td className="p-3 text-xs">{s.deals_discovered} / {s.deals_accepted} / {s.deals_rejected}</td>
                    <td className="p-3 text-xs text-slate-500">{formatIST(s.last_successful_event_at, "Never")}</td>
                    <td className="p-3 text-right">
                      {s.source_type !== "manual" && (
                        <button className="btn-secondary py-1 px-2.5 text-xs" onClick={() => setAuthModal(s)}>
                          <ShieldCheck className="h-3.5 w-3.5" /> Manage Auth
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {addOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-semibold">Add Deal Source</h3>
            <div className="space-y-3">
              <input className="input-field" placeholder="Source name" value={name} onChange={(e) => setName(e.target.value)} />
              <input className="input-field" placeholder="https://t.me/channelname" value={url} onChange={(e) => setUrl(e.target.value)} />
              <input className="input-field" placeholder="@channelname" value={handle} onChange={(e) => setHandle(e.target.value)} />
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setAddOpen(false)}>Cancel</button>
              <button className="btn-primary" disabled={!name.trim() || !url.trim()} onClick={() => addMut.mutate()}>Add Source</button>
            </div>
          </div>
        </div>
      )}

      {authModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-semibold">Authorization — {authModal.name}</h3>
            <p className="text-xs text-slate-500">
              Only mark as Authorized after receiving explicit permission from the channel owner.
            </p>
            <input className="input-field" placeholder="Permission evidence reference (optional)" value={evidence} onChange={(e) => setEvidence(e.target.value)} />
            <input className="input-field" placeholder="Note (optional)" value={authNote} onChange={(e) => setAuthNote(e.target.value)} />
            <div className="flex flex-wrap justify-end gap-2">
              <button className="btn-secondary" onClick={() => setAuthModal(null)}>Cancel</button>
              <button className="btn-danger" onClick={() => authMut.mutate({ id: authModal.id, status: "revoked", enabled: false })}>
                Disable / Revoke
              </button>
              <button className="btn-primary" onClick={() => authMut.mutate({ id: authModal.id, status: "authorized", enabled: true })}>
                Confirm Authorized & Enable
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
