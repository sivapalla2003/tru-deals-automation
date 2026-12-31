import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { formatINR } from "@/lib/format";
import type { PaymentItem } from "@/types/api";
import { AlertBanner, EmptyState, LoadingSkeleton, PageHeader, StatCard, StatusBadge } from "@/components/common/UI";

export function PaymentsPage() {
  const qc = useQueryClient();
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [netEarnings, setNetEarnings] = useState("");
  const [actualAmt, setActualAmt] = useState("");
  const [actualDate, setActualDate] = useState("");
  const [tds, setTds] = useState("");
  const [statusVal, setStatusVal] = useState("estimated");
  const [note, setNote] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["payments"],
    queryFn: () =>
      api.get<{
        items: PaymentItem[];
        summary: {
          total_paid: string;
          total_pending_or_estimated: string;
          neft_minimum_threshold_inr: string;
          payout_schedule_note: string;
        };
      }>("/api/payments"),
  });

  const reconcileMut = useMutation({
    mutationFn: () => api.post("/api/payments/reconcile"),
    onSuccess: () => {
      setToast({ type: "success", message: "Monthly payment summaries reconciled from imported reports." });
      qc.invalidateQueries({ queryKey: ["payments"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  const saveMut = useMutation({
    mutationFn: () =>
      api.post("/api/payments", {
        period_year: year,
        period_month: month,
        net_earnings: netEarnings ? Number(netEarnings) : undefined,
        actual_payment_amount: actualAmt ? Number(actualAmt) : undefined,
        actual_payment_date: actualDate || undefined,
        tds_deducted: tds ? Number(tds) : undefined,
        status: statusVal,
        reference_note: note || undefined,
      }),
    onSuccess: () => {
      setModalOpen(false);
      setToast({ type: "success", message: "Payment record saved." });
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (e: Error) => setToast({ type: "error", message: e.message }),
  });

  if (isLoading || !data) return <LoadingSkeleton rows={5} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Payment Tracker"
        subtitle="Track monthly Amazon India commission payouts, rollovers, TDS deductions, and confirmed receipts."
        actions={
          <div className="flex gap-2">
            <button className="btn-secondary" onClick={() => reconcileMut.mutate()}>
              <RefreshCw className="h-4 w-4" /> Reconcile from Reports
            </button>
            <button className="btn-primary" onClick={() => setModalOpen(true)}>
              <Plus className="h-4 w-4" /> Record / Update Payment
            </button>
          </div>
        }
      />

      {toast && <AlertBanner type={toast.type} message={toast.message} onClose={() => setToast(null)} />}

      <AlertBanner type="info" message={data.summary.payout_schedule_note + " Tru_deals never connects to bank accounts or collects banking credentials."} />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard label="Actual Payments Paid" value={formatINR(data.summary.total_paid)} accent="emerald" />
        <StatCard label="Estimated / Pending" value={formatINR(data.summary.total_pending_or_estimated)} accent="amber" sublabel="Not confirmed bank deposits" />
        <StatCard label="NEFT Min Threshold" value={formatINR(data.summary.neft_minimum_threshold_inr)} sublabel="Balances below roll over" />
      </div>

      {data.items.length === 0 ? (
        <EmptyState
          title="No payment records yet"
          description="Import Amazon Associates earnings or payment reports, then click Reconcile from Reports."
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-navy-950 uppercase text-slate-500 border-b border-slate-200 dark:border-navy-800">
                <tr>
                  <th className="p-3">Period</th>
                  <th className="p-3">Gross</th>
                  <th className="p-3">Adj.</th>
                  <th className="p-3">Net Earnings</th>
                  <th className="p-3">Rollover In / Out</th>
                  <th className="p-3">TDS</th>
                  <th className="p-3">Est. Payout Date</th>
                  <th className="p-3">Actual Paid</th>
                  <th className="p-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-navy-800">
                {data.items.map((p) => (
                  <tr key={p.id}>
                    <td className="p-3 font-semibold">{p.period_label}</td>
                    <td className="p-3">{formatINR(p.gross_commission)}</td>
                    <td className="p-3 text-rose-600">{formatINR(p.returns_adjustments)}</td>
                    <td className="p-3 font-medium">{formatINR(p.net_earnings)}</td>
                    <td className="p-3 text-slate-500">{formatINR(p.carried_forward_in)} / {formatINR(p.carried_forward_out)}</td>
                    <td className="p-3">{formatINR(p.tds_deducted)}</td>
                    <td className="p-3">{p.estimated_payout_date || "Rollover"}</td>
                    <td className="p-3 font-semibold text-emerald-700 dark:text-emerald-400">
                      {p.actual_payment_amount ? `${formatINR(p.actual_payment_amount)} (${p.actual_payment_date || "—"})` : "—"}
                    </td>
                    <td className="p-3"><StatusBadge status={p.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true">
          <div className="card max-w-md w-full p-6 space-y-3">
            <h3 className="text-lg font-semibold">Record / Update Monthly Payment</h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium mb-1">Year</label>
                <input type="number" className="input-field" value={year} onChange={(e) => setYear(Number(e.target.value))} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Month (1–12)</label>
                <input type="number" min={1} max={12} className="input-field" value={month} onChange={(e) => setMonth(Number(e.target.value))} />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Status</label>
              <select className="input-field" value={statusVal} onChange={(e) => setStatusVal(e.target.value)}>
                <option value="estimated">Estimated</option>
                <option value="pending">Pending</option>
                <option value="processing">Processing</option>
                <option value="paid">Paid (Confirmed Receipt)</option>
                <option value="adjusted">Adjusted</option>
                <option value="unknown">Unknown</option>
              </select>
            </div>
            <input type="number" step="0.01" className="input-field" placeholder="Net earnings (INR, optional)" value={netEarnings} onChange={(e) => setNetEarnings(e.target.value)} />
            <input type="number" step="0.01" className="input-field" placeholder="Actual payment amount received (INR)" value={actualAmt} onChange={(e) => setActualAmt(e.target.value)} />
            <input type="date" className="input-field" value={actualDate} onChange={(e) => setActualDate(e.target.value)} />
            <input type="number" step="0.01" className="input-field" placeholder="TDS deducted (INR, optional)" value={tds} onChange={(e) => setTds(e.target.value)} />
            <input className="input-field" placeholder="Reference note (never enter bank account numbers)" value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-secondary" onClick={() => setModalOpen(false)}>Cancel</button>
              <button className="btn-primary" onClick={() => saveMut.mutate()}>Save</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
