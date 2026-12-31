export function formatINR(value: string | number | null | undefined, emptyLabel = "Not available"): string {
  if (value === null || value === undefined || value === "") return emptyLabel;
  const num = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(num)) return emptyLabel;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatNumber(value: number | null | undefined, emptyLabel = "Not available"): string {
  if (value === null || value === undefined) return emptyLabel;
  return new Intl.NumberFormat("en-IN").format(value);
}

export function formatIST(iso: string | null | undefined, emptyLabel = "—"): string {
  if (!iso) return emptyLabel;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return emptyLabel;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(d) + " IST";
}

export function formatDateIST(iso: string | null | undefined, emptyLabel = "—"): string {
  if (!iso) return emptyLabel;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return emptyLabel;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
  }).format(d);
}

export function copyToClipboard(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text);
  }
  const el = document.createElement("textarea");
  el.value = text;
  document.body.appendChild(el);
  el.select();
  document.execCommand("copy");
  document.body.removeChild(el);
  return Promise.resolve();
}

export const DATE_PRESETS = [
  { value: "today", label: "Today" },
  { value: "yesterday", label: "Yesterday" },
  { value: "last_7_days", label: "Last 7 days" },
  { value: "last_30_days", label: "Last 30 days" },
  { value: "current_month", label: "Current month" },
  { value: "previous_month", label: "Previous month" },
  { value: "current_year", label: "Current year" },
  { value: "custom", label: "Custom range" },
];
