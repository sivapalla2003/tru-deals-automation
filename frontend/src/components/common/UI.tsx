import React from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

const STATUS_STYLES: Record<string, string> = {
  published: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  verified: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  authorized: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  paid: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  connected: "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300",
  approved: "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300",
  scheduled: "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-300",
  processing: "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-300",
  queued: "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-300",
  pending: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  permission_pending: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  pending_confirmation: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  estimated: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  partial: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  ambiguous: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-300",
  adjusted: "bg-violet-100 text-violet-800 dark:bg-violet-900/40 dark:text-violet-300",
  failed: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
  rejected: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
  denied: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
  revoked: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
  error: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
  duplicate: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
  archived: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
  disabled: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
  not_configured: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
  cancelled: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
  unknown: "bg-slate-200 text-slate-700 dark:bg-navy-800 dark:text-slate-300",
};

export function StatusBadge({ status }: { status: string }) {
  const key = (status || "unknown").toLowerCase();
  const label = key.replace(/_/g, " ");
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium capitalize whitespace-nowrap ${
        STATUS_STYLES[key] || STATUS_STYLES.unknown
      }`}
    >
      {label}
    </span>
  );
}

export function StatCard({
  label,
  value,
  sublabel,
  icon,
  accent = "default",
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ReactNode;
  accent?: "default" | "emerald" | "amber" | "rose";
}) {
  const valClass =
    accent === "emerald"
      ? "text-emerald-700 dark:text-emerald-400"
      : accent === "amber"
      ? "text-amber-700 dark:text-amber-400"
      : accent === "rose"
      ? "text-rose-700 dark:text-rose-400"
      : "text-navy-900 dark:text-white";
  return (
    <div className="card p-4 flex flex-col gap-1.5">
      <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
        <span className="text-xs font-medium uppercase tracking-wide">{label}</span>
        {icon}
      </div>
      <div className={`text-2xl font-semibold tracking-tight ${valClass}`}>{value}</div>
      {sublabel && <div className="text-xs text-slate-500 dark:text-slate-400">{sublabel}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-navy-900 dark:text-white">{title}</h1>
        {subtitle && <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 animate-pulse" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-12 rounded-lg bg-slate-200/80 dark:bg-navy-800/80" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  icon,
  action,
}: {
  title: string;
  description: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="card p-10 flex flex-col items-center justify-center text-center gap-2">
      {icon && <div className="text-slate-400 dark:text-slate-500 mb-1">{icon}</div>}
      <h3 className="text-base font-semibold text-navy-900 dark:text-white">{title}</h3>
      <p className="text-sm text-slate-500 dark:text-slate-400 max-w-md">{description}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function AlertBanner({
  type = "info",
  message,
  onClose,
}: {
  type?: "info" | "success" | "error" | "warning";
  message: string;
  onClose?: () => void;
}) {
  const styles = {
    info: "bg-sky-50 border-sky-200 text-sky-900 dark:bg-sky-950/50 dark:border-sky-800 dark:text-sky-200",
    success: "bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/50 dark:border-emerald-800 dark:text-emerald-200",
    warning: "bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-200",
    error: "bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-200",
  };
  const Icon = type === "success" ? CheckCircle2 : type === "error" || type === "warning" ? AlertCircle : Info;
  return (
    <div role="alert" className={`flex items-start gap-2.5 rounded-lg border px-4 py-3 text-sm ${styles[type]}`}>
      <Icon className="h-4 w-4 mt-0.5 shrink-0" />
      <div className="flex-1">{message}</div>
      {onClose && (
        <button onClick={onClose} className="opacity-70 hover:opacity-100" aria-label="Dismiss">
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  danger = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
      <div className="card max-w-md w-full p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-navy-900 dark:text-white">{title}</h3>
        <p className="text-sm text-slate-600 dark:text-slate-300 mt-2">{description}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button className="btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button className={danger ? "btn-danger" : "btn-primary"} onClick={onConfirm}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
