import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FileSpreadsheet,
  LayoutDashboard,
  Link2,
  LogOut,
  Menu,
  Moon,
  Radio,
  Settings,
  Sun,
  Tag,
  Wallet,
  Wrench,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatIST } from "@/lib/format";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/deals", label: "Deals Management", icon: Tag },
  { to: "/links", label: "Link Generator", icon: Link2 },
  { to: "/automation", label: "Automation Center", icon: Cpu },
  { to: "/sources", label: "Source Management", icon: Radio },
  { to: "/analytics", label: "Earnings Analytics", icon: BarChart3 },
  { to: "/payments", label: "Payment Tracker", icon: Wallet },
  { to: "/reports", label: "Report Imports", icon: FileSpreadsheet },
  { to: "/wizard", label: "Integration Wizard", icon: Wrench },
  { to: "/logs", label: "Activity Logs", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function DashboardLayout({ userEmail }: { userEmail: string }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [dark, setDark] = useState(() => localStorage.getItem("trudeals_theme") === "dark");
  const navigate = useNavigate();
  const qc = useQueryClient();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("trudeals_theme", dark ? "dark" : "light");
  }, [dark]);

  const { data: notifData } = useQuery({
    queryKey: ["notifications"],
    queryFn: () =>
      api.get<{
        unread_count: number;
        items: Array<{ id: string; title: string; message: string; severity: string; is_read: boolean; created_at: string }>;
      }>("/api/notifications"),
    refetchInterval: 60000,
  });

  const handleLogout = async () => {
    await api.post("/api/auth/logout");
    qc.clear();
    navigate("/login");
    window.location.reload();
  };

  const handleMarkRead = async () => {
    await api.post("/api/notifications/mark-read");
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-navy-950">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen bg-navy-900 text-slate-200 border-r border-navy-800 flex flex-col transition-all duration-200 ${
          collapsed ? "w-16" : "w-64"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-navy-800 shrink-0">
          {!collapsed && (
            <div className="flex items-center gap-2 min-w-0">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-600 text-white font-bold text-xs shrink-0">
                Td
              </span>
              <span className="font-bold text-lg tracking-tight text-white truncate">
                Tru<span className="text-emerald-400">_deals</span>
              </span>
            </div>
          )}
          <button
            className="hidden lg:inline-flex p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-navy-800"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-0.5" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-emerald-600/20 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white border border-transparent"
                }`
              }
              title={collapsed ? label : undefined}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-navy-800 shrink-0">
          {!collapsed && (
            <div className="text-xs text-slate-400 truncate mb-2 px-1" title={userEmail}>
              {userEmail}
            </div>
          )}
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-300 hover:bg-navy-800 hover:text-white transition-colors"
            title="Sign out"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 h-16 bg-white/95 dark:bg-navy-900/95 backdrop-blur border-b border-slate-200 dark:border-navy-800 px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <span className="font-medium text-navy-900 dark:text-slate-200">amazon.in</span>
              <span>•</span>
              <code className="bg-slate-100 dark:bg-navy-800 px-1.5 py-0.5 rounded text-emerald-700 dark:text-emerald-400">
                genztrudeals-21
              </code>
              <span>•</span>
              <span>IST (Asia/Kolkata)</span>
            </div>
          </div>

          <div className="flex items-center gap-2 relative">
            <button
              onClick={() => setDark((d) => !d)}
              className="p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800"
              aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              onClick={() => setNotifOpen((o) => !o)}
              className="relative p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {(notifData?.unread_count || 0) > 0 && (
                <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-emerald-500" />
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 top-12 w-80 card shadow-xl p-3 z-50">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-semibold">Notifications</span>
                  <button onClick={handleMarkRead} className="text-xs text-emerald-600 hover:underline">
                    Mark all read
                  </button>
                </div>
                <div className="max-h-64 overflow-y-auto space-y-2">
                  {(notifData?.items || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-4 text-center">No notifications yet.</p>
                  ) : (
                    notifData!.items.map((n) => (
                      <div
                        key={n.id}
                        className={`p-2 rounded-lg text-xs border ${
                          n.is_read
                            ? "border-slate-100 dark:border-navy-800"
                            : "border-emerald-200 dark:border-emerald-800 bg-emerald-50/50 dark:bg-emerald-950/30"
                        }`}
                      >
                        <div className="font-medium text-navy-900 dark:text-white">{n.title}</div>
                        <div className="text-slate-600 dark:text-slate-300 mt-0.5">{n.message}</div>
                        <div className="text-slate-400 mt-1">{formatIST(n.created_at)}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>

        <footer className="border-t border-slate-200 dark:border-navy-800 px-6 py-3 text-xs text-slate-500 dark:text-slate-400 flex flex-wrap justify-between gap-2">
          <span>Tru_deals — Amazon India Affiliate Automation & Analytics</span>
          <span>As an Amazon Associate I earn from qualifying purchases.</span>
        </footer>
      </div>
    </div>
  );
}
