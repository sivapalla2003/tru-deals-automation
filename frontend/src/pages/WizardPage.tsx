import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, FlaskConical, Play, Send, Sparkles, Webhook } from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";
import type { IntegrationItem } from "@/types/api";
import { AlertBanner, ConfirmDialog, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/common/UI";

interface WizardData {
  env_flags: {
    telegram_bot_configured: boolean;
    telegram_webhook_secret_configured: boolean;
    telegram_mtproto_configured: boolean;
    amazon_creators_configured: boolean;
    gemini_configured: boolean;
    using_postgresql: boolean;
    app_env: string;
  };
  items: IntegrationItem[];
}

export function WizardPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ type: "success" | "error" | "info"; message: string } | null>(null);
  const [captionPreview, setCaptionPreview] = useState<string | null>(null);
  const [confirmDestOpen, setConfirmDestOpen] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["wizard"],
    queryFn: () => api.get<WizardData>("/api/integrations/wizard"),
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["wizard"] });
    qc.invalidateQueries({ queryKey: ["overview"] });
    qc.invalidateQueries({ queryKey: ["automation-status"] });
  };

  const confirmDestMut = useMutation({
    mutationFn: (confirmed: boolean) =>
      api.post("/api/integrations/confirm-destination-approval", { confirmed }),
    onSuccess: () => {
      setToast({ type: "success", message: "Destination approval status updated." });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const tgTestMut = useMutation({
    mutationFn: () => api.post<{ bot_username: string; chat_title: string; can_post_messages: boolean }>("/api/integrations/telegram/test-connection"),
    onSuccess: (res) => {
      setToast({
        type: "success",
        message: `Connected @${res.bot_username} to '${res.chat_title}' (can_post_messages=${res.can_post_messages}).`,
      });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const webhookMut = useMutation({
    mutationFn: () => api.post<{ webhook_url: string }>("/api/integrations/telegram/register-webhook"),
    onSuccess: (res) => setToast({ type: "success", message: `Webhook registered at ${res.webhook_url}` }),
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const geminiMut = useMutation({
    mutationFn: () => api.post<{ provider: string; caption_text: string; fallback_reason: string | null }>("/api/integrations/gemini/test-caption"),
    onSuccess: (res) => {
      setCaptionPreview(res.caption_text);
      setToast({
        type: "info",
        message: `Caption generated using '${res.provider}'${res.fallback_reason ? ` (${res.fallback_reason})` : ""}.`,
      });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const testPostMut = useMutation({
    mutationFn: () => api.post<{ message_id: string }>("/api/integrations/telegram/send-test-post"),
    onSuccess: (res) => {
      setToast({ type: "success", message: `Labeled test post sent (message ID ${res.message_id}).` });
      invalidate();
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  if (isLoading || !data) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integration Setup Wizard"
        subtitle="Guided 12-step checklist for safely connecting Amazon India, Telegram, Gemini AI, and PostgreSQL."
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      {/* Environment Secret Presence Summary */}
      <div className="card p-4 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
        {[
          { label: "PostgreSQL", ok: data.env_flags.using_postgresql },
          { label: "TG Bot Token", ok: data.env_flags.telegram_bot_configured },
          { label: "TG Webhook Secret", ok: data.env_flags.telegram_webhook_secret_configured },
          { label: "TG MTProto", ok: data.env_flags.telegram_mtproto_configured },
          { label: "Creators API", ok: data.env_flags.amazon_creators_configured },
          { label: "Gemini API", ok: data.env_flags.gemini_configured },
        ].map((flag) => (
          <div key={flag.label} className="p-2.5 rounded-lg bg-slate-50 dark:bg-navy-950 border border-slate-200 dark:border-navy-800 flex items-center justify-between">
            <span className="font-medium">{flag.label}</span>
            <span className={`font-semibold ${flag.ok ? "text-emerald-600" : "text-slate-400"}`}>
              {flag.ok ? "Set" : "Unset"}
            </span>
          </div>
        ))}
      </div>

      {/* 12 Steps */}
      <div className="space-y-3">
        {data.items.map((item) => (
          <div key={item.key} className="card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="h-7 w-7 rounded-full bg-navy-900 dark:bg-navy-700 text-white text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                {item.step_order}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold text-sm text-navy-900 dark:text-white">{item.display_name}</h3>
                  <StatusBadge status={item.status} />
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">{item.summary}</p>
                {item.last_error && <p className="text-xs text-rose-600 mt-1">{item.last_error}</p>}
                <div className="flex flex-wrap items-center gap-3 mt-1.5 text-[11px] text-slate-400">
                  {item.last_checked_at && <span>Checked: {formatIST(item.last_checked_at)}</span>}
                  {item.docs_url && (
                    <a href={item.docs_url} target="_blank" rel="noreferrer" className="text-emerald-600 hover:underline inline-flex items-center gap-1">
                      Official Docs <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 shrink-0">
              {item.key === "amazon_destination_approval" && (
                <button className="btn-secondary text-xs py-1.5" onClick={() => setConfirmDestOpen(true)}>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Approval
                </button>
              )}
              {item.key === "telegram_connection_test" && (
                <>
                  <button className="btn-secondary text-xs py-1.5" onClick={() => tgTestMut.mutate()} disabled={tgTestMut.isPending}>
                    <Play className="h-3.5 w-3.5" /> Test Connection
                  </button>
                  <button className="btn-secondary text-xs py-1.5" onClick={() => webhookMut.mutate()} disabled={webhookMut.isPending}>
                    <Webhook className="h-3.5 w-3.5" /> Set Webhook
                  </button>
                </>
              )}
              {item.key === "gemini_api" && (
                <button className="btn-secondary text-xs py-1.5" onClick={() => geminiMut.mutate()} disabled={geminiMut.isPending}>
                  <Sparkles className="h-3.5 w-3.5" /> Test Caption
                </button>
              )}
              {item.key === "test_post" && (
                <button className="btn-primary text-xs py-1.5" onClick={() => testPostMut.mutate()} disabled={testPostMut.isPending}>
                  <Send className="h-3.5 w-3.5" /> Send Test Post
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {captionPreview && (
        <div className="card p-5 space-y-2">
          <h3 className="font-semibold text-sm flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-emerald-600" /> Sample Generated Bilingual Caption
          </h3>
          <pre className="whitespace-pre-wrap text-xs bg-slate-50 dark:bg-navy-950 p-4 rounded-lg border border-slate-200 dark:border-navy-800 font-sans">
            {captionPreview}
          </pre>
        </div>
      )}

      <ConfirmDialog
        open={confirmDestOpen}
        title="Confirm Amazon Destination Approval?"
        description="Confirm ONLY after you have listed https://t.me/tru_deals in your Amazon Associates Central account and ensured it is publicly accessible with required disclosures."
        confirmLabel="Yes, @tru_deals Is Approved"
        onCancel={() => setConfirmDestOpen(false)}
        onConfirm={() => {
          confirmDestMut.mutate(true);
          setConfirmDestOpen(false);
        }}
      />
    </div>
  );
}
