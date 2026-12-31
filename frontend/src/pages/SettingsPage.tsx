import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { AlertBanner, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

interface SettingsResp {
  settings: Record<string, unknown>;
  marketplaces: Array<{
    code: string;
    name: string;
    domain: string;
    currency: string;
    is_enabled: boolean;
    supports_api: boolean;
    compliance_notes: string | null;
  }>;
  secrets_note: string;
}

export function SettingsPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const { data, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<SettingsResp>("/api/settings"),
  });

  const [form, setForm] = useState({
    app_name: "Tru_deals",
    associate_tag: "genztrudeals-21",
    destination_channel: "@tru_deals",
    affiliate_disclosure: "",
    caption_template: "",
    timezone: "Asia/Kolkata",
    currency: "INR",
    notifications_failed_posts: true,
    notifications_report_imports: true,
    notifications_integration_errors: true,
  });

  useEffect(() => {
    if (data?.settings) {
      const s = data.settings;
      setForm({
        app_name: String(s.app_name || "Tru_deals"),
        associate_tag: String(s.associate_tag || "genztrudeals-21"),
        destination_channel: String(s.destination_channel || "@tru_deals"),
        affiliate_disclosure: String(s.affiliate_disclosure || ""),
        caption_template: String(s.caption_template || ""),
        timezone: String(s.timezone || "Asia/Kolkata"),
        currency: String(s.currency || "INR"),
        notifications_failed_posts: Boolean(s.notifications_failed_posts ?? true),
        notifications_report_imports: Boolean(s.notifications_report_imports ?? true),
        notifications_integration_errors: Boolean(s.notifications_integration_errors ?? true),
      });
    }
  }, [data]);

  const saveMut = useMutation({
    mutationFn: () => api.patch("/api/settings", { updates: form }),
    onSuccess: () => {
      setToast({ type: "success", message: "Settings saved successfully." });
      qc.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  if (isLoading || !data) return <LoadingSkeleton rows={5} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" subtitle="Configure Tru_deals branding, Amazon India tag, bilingual disclosure, caption template, and marketplace roadmap." />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      <AlertBanner type="info" message={data.secrets_note} />

      <div className="card p-6 space-y-4">
        <h2 className="font-semibold">General & Affiliate Configuration</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium mb-1">Application Name</label>
            <input className="input-field" value={form.app_name} onChange={(e) => setForm({ ...form, app_name: e.target.value })} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Amazon Associate Tracking ID</label>
            <input className="input-field font-mono" value={form.associate_tag} onChange={(e) => setForm({ ...form, associate_tag: e.target.value })} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Destination Telegram Channel</label>
            <input className="input-field font-mono" value={form.destination_channel} onChange={(e) => setForm({ ...form, destination_channel: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Currency</label>
              <input className="input-field" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Timezone</label>
              <input className="input-field" value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />
            </div>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">Mandatory Affiliate Disclosure</label>
          <input className="input-field" value={form.affiliate_disclosure} onChange={(e) => setForm({ ...form, affiliate_disclosure: e.target.value })} />
        </div>

        <div>
          <label className="block text-xs font-medium mb-1">
            Deterministic Bilingual Caption Template (placeholders: <code>{"{title}"}</code>, <code>{"{price_line}"}</code>, <code>{"{affiliate_url}"}</code>, <code>{"{disclosure}"}</code>)
          </label>
          <textarea rows={9} className="input-field font-mono text-xs" value={form.caption_template} onChange={(e) => setForm({ ...form, caption_template: e.target.value })} />
        </div>

        <div className="space-y-2 pt-2 border-t border-slate-100 dark:border-navy-800 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.notifications_failed_posts} onChange={(e) => setForm({ ...form, notifications_failed_posts: e.target.checked })} />
            Notify on failed Telegram posts
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.notifications_report_imports} onChange={(e) => setForm({ ...form, notifications_report_imports: e.target.checked })} />
            Notify on completed report imports
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.notifications_integration_errors} onChange={(e) => setForm({ ...form, notifications_integration_errors: e.target.checked })} />
            Notify on integration errors
          </label>
        </div>

        <button className="btn-primary" onClick={() => saveMut.mutate()} disabled={saveMut.isPending}>
          <Save className="h-4 w-4" /> Save Settings
        </button>
      </div>

      <div className="card p-6 space-y-3">
        <h2 className="font-semibold">Marketplaces (Future Expansion Ready)</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.marketplaces.map((m) => (
            <div key={m.code} className="p-4 rounded-lg border border-slate-200 dark:border-navy-800 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">{m.name}</span>
                <StatusBadge status={m.is_enabled ? "authorized" : "disabled"} />
              </div>
              <div className="text-xs text-slate-500">{m.domain} • {m.currency}</div>
              {m.compliance_notes && <p className="text-xs text-slate-600 dark:text-slate-300">{m.compliance_notes}</p>}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
