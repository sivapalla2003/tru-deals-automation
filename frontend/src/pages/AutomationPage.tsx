import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OctagonX, Power, RefreshCw, Save, ShieldCheck, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { AlertBanner, ConfirmDialog, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

interface AutoStatus {
  settings: {
    automation_enabled: boolean;
    emergency_stop: boolean;
    posting_mode: string;
    source_permission_confirmed: boolean;
    destination_approval_confirmed: boolean;
    daily_post_limit: number;
    min_post_delay_seconds: number;
    quiet_hours_enabled: boolean;
    quiet_hours_start: string;
    quiet_hours_end: string;
    duplicate_cooldown_hours: number;
    max_publish_retries: number;
    retry_base_delay_seconds: number;
  };
  gates: {
    auto_publish_ready: boolean;
    auto_block_reason: string | null;
    manual_publish_ready: boolean;
    manual_block_reason: string | null;
  };
  destinations: Array<{
    id: string;
    name: string;
    handle: string;
    url: string;
    amazon_approval_status: string;
    bot_admin_verified: boolean;
    bot_can_post_messages: boolean;
  }>;
  jobs: Array<{
    id: string;
    deal_id: string;
    status: string;
    attempts: number;
    max_attempts: number;
    last_error: string | null;
    created_at: string | null;
  }>;
  activity: Array<{
    id: string;
    category: string;
    level: string;
    action: string;
    actor: string;
    message: string;
    created_at: string | null;
  }>;
}

export function AutomationPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [confirmStop, setConfirmStop] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["automation-status"],
    queryFn: () => api.get<AutoStatus>("/api/automation/status"),
  });

  const [form, setForm] = useState<AutoStatus["settings"] | null>(null);
  useEffect(() => {
    if (data?.settings) setForm(data.settings);
  }, [data]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["automation-status"] });
    qc.invalidateQueries({ queryKey: ["overview"] });
  };

  const configMut = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.patch("/api/automation/config", payload),
    onSuccess: () => {
      setToast({ type: "success", message: "Automation settings saved." });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const stopMut = useMutation({
    mutationFn: (active: boolean) => api.post("/api/automation/emergency-stop", { active }),
    onSuccess: (_r, active) => {
      setToast({ type: active ? "error" : "success", message: active ? "Emergency Stop ACTIVATED." : "Emergency Stop cleared." });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  if (isLoading || !data || !form) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Automation Control Center"
        subtitle="Global safety gates, posting rules, retry backoff, destination health, and persistent job queue."
        actions={
          <div className="flex flex-wrap gap-2">
            {!form.automation_enabled && !form.emergency_stop && (
              <button
                className="btn-primary"
                onClick={() => configMut.mutate({ automation_enabled: true, posting_mode: "automatic" })}
              >
                <Power className="h-4 w-4" /> START AUTOMATIC DEAL PUBLISHING
              </button>
            )}
            {form.automation_enabled && !form.emergency_stop && (
              <button
                className="btn-secondary"
                onClick={() => configMut.mutate({ automation_enabled: false })}
              >
                <Power className="h-4 w-4" /> Pause Automation
              </button>
            )}
            {form.emergency_stop ? (
              <button className="btn-primary" onClick={() => stopMut.mutate(false)}>
                <ShieldCheck className="h-4 w-4" /> Clear Emergency Stop
              </button>
            ) : (
              <button className="btn-danger" onClick={() => setConfirmStop(true)}>
                <OctagonX className="h-4 w-4" /> Emergency Stop
              </button>
            )}
          </div>
        }
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      {!data.gates.auto_publish_ready && (
        <AlertBanner
          type="warning"
          message={`Automatic publishing is blocked: ${data.gates.auto_block_reason}`}
        />
      )}

      {/* Global Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5 space-y-4">
          <h2 className="font-semibold">Global Publishing Controls</h2>

          <div className="flex items-center justify-between py-2 border-b border-slate-100 dark:border-navy-800">
            <div>
              <div className="text-sm font-medium">Global Automation Switch</div>
              <div className="text-xs text-slate-500">OFF by default. Requires Amazon approval for @tru_deals.</div>
            </div>
            <button
              className={form.automation_enabled ? "btn-primary" : "btn-secondary"}
              onClick={() => configMut.mutate({ automation_enabled: !form.automation_enabled })}
            >
              <Power className="h-4 w-4" /> {form.automation_enabled ? "ON" : "OFF"}
            </button>
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium">Posting Mode</label>
            <select className="input-field" value={form.posting_mode} onChange={(e) => setForm({ ...form, posting_mode: e.target.value })}>
              <option value="manual_approval">Manual Approval (Recommended)</option>
              <option value="automatic">Automatic (Requires all safety gates verified)</option>
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Daily Post Limit</label>
              <input type="number" className="input-field" value={form.daily_post_limit} onChange={(e) => setForm({ ...form, daily_post_limit: Number(e.target.value) })} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Min Delay Between Posts (s)</label>
              <input type="number" className="input-field" value={form.min_post_delay_seconds} onChange={(e) => setForm({ ...form, min_post_delay_seconds: Number(e.target.value) })} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Duplicate Cooldown (hours)</label>
              <input type="number" className="input-field" value={form.duplicate_cooldown_hours} onChange={(e) => setForm({ ...form, duplicate_cooldown_hours: Number(e.target.value) })} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Max Retry Attempts</label>
              <input type="number" className="input-field" value={form.max_publish_retries} onChange={(e) => setForm({ ...form, max_publish_retries: Number(e.target.value) })} />
            </div>
          </div>

          <div className="border-t border-slate-100 dark:border-navy-800 pt-3 space-y-2">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.quiet_hours_enabled} onChange={(e) => setForm({ ...form, quiet_hours_enabled: e.target.checked })} />
              Enable Quiet Hours (IST)
            </label>
            {form.quiet_hours_enabled && (
              <div className="grid grid-cols-2 gap-3">
                <input type="time" className="input-field" value={form.quiet_hours_start} onChange={(e) => setForm({ ...form, quiet_hours_start: e.target.value })} />
                <input type="time" className="input-field" value={form.quiet_hours_end} onChange={(e) => setForm({ ...form, quiet_hours_end: e.target.value })} />
              </div>
            )}
          </div>

          <button
            className="btn-primary"
            onClick={() =>
              configMut.mutate({
                posting_mode: form.posting_mode,
                daily_post_limit: form.daily_post_limit,
                min_post_delay_seconds: form.min_post_delay_seconds,
                duplicate_cooldown_hours: form.duplicate_cooldown_hours,
                max_publish_retries: form.max_publish_retries,
                quiet_hours_enabled: form.quiet_hours_enabled,
                quiet_hours_start: form.quiet_hours_start,
                quiet_hours_end: form.quiet_hours_end,
              })
            }
          >
            <Save className="h-4 w-4" /> Save Rules
          </button>
        </div>

        {/* Destinations & Activity */}
        <div className="space-y-6">
          <div className="card p-5 space-y-3">
            <h2 className="font-semibold">Destination Channel</h2>
            {data.destinations.map((d) => (
              <div key={d.id} className="p-3 rounded-lg border border-slate-200 dark:border-navy-800 space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{d.name} ({d.handle})</span>
                  <StatusBadge status={d.amazon_approval_status} />
                </div>
                <div className="text-xs text-slate-500 flex flex-wrap gap-3">
                  <span>Bot Admin Verified: <strong>{d.bot_admin_verified ? "Yes" : "No"}</strong></span>
                  <span>Can Post Messages: <strong>{d.bot_can_post_messages ? "Yes" : "No"}</strong></span>
                </div>
              </div>
            ))}
          </div>

          <div className="card p-5 space-y-3">
            <h2 className="font-semibold">Recent Automation Timeline</h2>
            <div className="space-y-2 max-h-60 overflow-y-auto text-xs">
              {data.activity.map((a) => (
                <div key={a.id} className="flex items-start justify-between gap-2 py-1.5 border-b border-slate-100 dark:border-navy-800 last:border-0">
                  <div>
                    <div className="font-medium text-navy-900 dark:text-white">{a.message}</div>
                    <div className="text-slate-400">{a.category} • {a.actor}</div>
                  </div>
                  <span className="text-slate-400 whitespace-nowrap">{formatIST(a.created_at)}</span>
                </div>
              ))}
              {data.activity.length === 0 && <p className="text-slate-500 py-4 text-center">No automation events yet.</p>}
            </div>
          </div>
        </div>
      </div>

      {/* Persistent Publishing Queue */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-navy-800 font-semibold text-sm">
          Publishing Jobs Queue ({data.jobs.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500 border-b border-slate-200 dark:border-navy-800">
              <tr>
                <th className="p-3">Job ID</th>
                <th className="p-3">Status</th>
                <th className="p-3">Attempts</th>
                <th className="p-3">Last Error</th>
                <th className="p-3">Created</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
              {data.jobs.map((j) => (
                <tr key={j.id}>
                  <td className="p-3 font-mono">{j.id.slice(0, 8)}...</td>
                  <td className="p-3"><StatusBadge status={j.status} /></td>
                  <td className="p-3">{j.attempts} / {j.max_attempts}</td>
                  <td className="p-3 text-rose-600 max-w-xs truncate">{j.last_error || "—"}</td>
                  <td className="p-3 text-slate-500">{formatIST(j.created_at)}</td>
                  <td className="p-3 text-right space-x-1">
                    {["failed", "ambiguous", "queued"].includes(j.status) && (
                      <button
                        className="btn-secondary py-1 px-2 text-xs"
                        onClick={async () => {
                          try {
                            await api.post(`/api/automation/jobs/${j.id}/retry`);
                            setToast({ type: "success", message: "Job published." });
                            invalidate();
                          } catch (e) {
                            setToast({ type: "error", message: e instanceof Error ? e.message : "Retry failed." });
                          }
                        }}
                      >
                        <RefreshCw className="h-3 w-3" /> Retry
                      </button>
                    )}
                    {["queued", "scheduled"].includes(j.status) && (
                      <button
                        className="btn-secondary py-1 px-2 text-xs"
                        onClick={async () => {
                          await api.post(`/api/automation/jobs/${j.id}/cancel`);
                          invalidate();
                        }}
                      >
                        <XCircle className="h-3 w-3" /> Cancel
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {data.jobs.length === 0 && (
                <tr><td colSpan={6} className="p-6 text-center text-slate-500">Queue is empty.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <ConfirmDialog
        open={confirmStop}
        title="Activate Emergency Stop?"
        description="This immediately turns OFF global automation and cancels all queued or scheduled publishing jobs."
        confirmLabel="Activate Stop"
        danger
        onCancel={() => setConfirmStop(false)}
        onConfirm={() => {
          stopMut.mutate(true);
          setConfirmStop(false);
        }}
      />
    </div>
  );
}
