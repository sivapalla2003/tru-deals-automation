import React, { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { AlertBanner } from "@/components/common/UI";

export function AuthPage({
  setupRequired,
  requiresToken,
  onSuccess,
}: {
  setupRequired: boolean;
  requiresToken: boolean;
  onSuccess: () => void;
}) {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("Tru_deals Owner");
  const [password, setPassword] = useState("");
  const [setupToken, setSetupToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (setupRequired) {
        await api.post("/api/auth/setup", {
          email,
          full_name: fullName,
          password,
          setup_token: requiresToken ? setupToken : undefined,
        });
      } else {
        await api.post("/api/auth/login", { email, password });
      }
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-navy-950 via-navy-900 to-navy-800 px-4 py-12">
      <div className="w-full max-w-md bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-700 rounded-2xl shadow-2xl p-8">
        <div className="flex flex-col items-center text-center mb-6">
          <div className="h-12 w-12 rounded-xl bg-emerald-600 text-white flex items-center justify-center font-bold text-lg mb-3 shadow">
            Td
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900 dark:text-white">
            Tru<span className="text-emerald-600 dark:text-emerald-400">_deals</span>
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            {setupRequired
              ? "First-Run Administrator Setup"
              : "Affiliate Automation & Revenue Analytics"}
          </p>
        </div>

        {setupRequired && (
          <div className="mb-4">
            <AlertBanner
              type="info"
              message="No administrator account exists yet. Create your owner account securely. Public registration is disabled permanently after setup."
            />
          </div>
        )}

        {error && (
          <div className="mb-4">
            <AlertBanner type="error" message={error} onClose={() => setError(null)} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {setupRequired && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="full-name">
                Full name
              </label>
              <input
                id="full-name"
                type="text"
                className="input-field"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="auth-email">
              Administrator email
            </label>
            <input
              id="auth-email"
              type="email"
              className="input-field"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@example.com"
              autoComplete="email"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="auth-password">
              Password {setupRequired && "(min 10 chars, upper/lower/digit)"}
            </label>
            <input
              id="auth-password"
              type="password"
              className="input-field"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={setupRequired ? "new-password" : "current-password"}
              required
            />
          </div>

          {setupRequired && requiresToken && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="setup-token">
                First-Run Setup Token (from env)
              </label>
              <input
                id="setup-token"
                type="password"
                className="input-field"
                value={setupToken}
                onChange={(e) => setSetupToken(e.target.value)}
                required
              />
            </div>
          )}

          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            {setupRequired ? <ShieldCheck className="h-4 w-4" /> : <Lock className="h-4 w-4" />}
            {loading ? "Processing..." : setupRequired ? "Create Owner Account" : "Sign in to Dashboard"}
          </button>
        </form>

        <p className="text-[11px] text-center text-slate-400 mt-6">
          Protected by Argon2id hashing, HTTP-only sessions & CSRF tokens.
        </p>
      </div>
    </div>
  );
}
