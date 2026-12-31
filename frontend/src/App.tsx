import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { AuthStatus } from "@/types/api";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { AuthPage } from "@/pages/AuthPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { DealsPage } from "@/pages/DealsPage";
import { LinkGeneratorPage } from "@/pages/LinkGeneratorPage";
import { AutomationPage } from "@/pages/AutomationPage";
import { SourcesPage } from "@/pages/SourcesPage";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { PaymentsPage } from "@/pages/PaymentsPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { WizardPage } from "@/pages/WizardPage";
import { LogsPage } from "@/pages/LogsPage";
import { SettingsPage } from "@/pages/SettingsPage";

export function App() {
  const qc = useQueryClient();
  const { data: auth, isLoading } = useQuery({
    queryKey: ["auth-status"],
    queryFn: () => api.get<AuthStatus>("/api/auth/status"),
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-navy-950">
        <div className="text-sm text-slate-500 animate-pulse">Loading Tru_deals...</div>
      </div>
    );
  }

  if (!auth?.authenticated || auth.setup_required) {
    return (
      <AuthPage
        setupRequired={Boolean(auth?.setup_required)}
        requiresToken={Boolean(auth?.setup_requires_token)}
        onSuccess={() => qc.invalidateQueries({ queryKey: ["auth-status"] })}
      />
    );
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<DashboardLayout userEmail={auth.user?.email || "owner"} />}>
          <Route index element={<OverviewPage />} />
          <Route path="/deals" element={<DealsPage />} />
          <Route path="/links" element={<LinkGeneratorPage />} />
          <Route path="/automation" element={<AutomationPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/payments" element={<PaymentsPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/wizard" element={<WizardPage />} />
          <Route path="/logs" element={<LogsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
