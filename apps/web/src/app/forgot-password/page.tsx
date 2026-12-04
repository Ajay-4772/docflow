"use client";

import { motion } from "framer-motion";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { apiFetch } from "@/lib/api";

type ForgotPasswordOut = {
  message: string;
  dev_reset_url?: string | null;
};

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ForgotPasswordOut | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiFetch<ForgotPasswordOut>("/api/v1/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request password reset");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-[calc(100vh-57px)] max-w-md flex-col justify-center px-6 py-12">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
        className="surface-card p-8 shadow-sm"
      >
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
          Request password reset
        </h1>
        <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
          Submit your work email to log a password reset request. Your Vorzon Docs administrator can
          provide your one-time reset link (valid for 30 minutes).
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
          >
            {error}
          </div>
        )}

        {result ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-lg border border-emerald-200 bg-[var(--accent-soft)] px-3.5 py-3 text-xs text-[#115e59]">
              {result.message}
            </div>
            {result.dev_reset_url && (
              <div className="rounded-lg border border-[var(--border)] bg-[#fafbfa] p-3 text-xs">
                <p className="font-medium text-[var(--ink)]">Local dev reset link:</p>
                <a
                  href={result.dev_reset_url}
                  className="mt-1 block break-all font-mono text-[11px] text-[var(--accent)] hover:underline"
                >
                  {result.dev_reset_url}
                </a>
              </div>
            )}
            <Link
              href="/login"
              className="inline-flex w-full items-center justify-center rounded-lg border border-[var(--border)] bg-white px-4 py-2 text-xs font-medium text-[var(--ink)] hover:bg-[var(--bg-soft)]"
            >
              Back to Sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="reset-email" className="block text-xs font-medium text-[var(--ink)]">
                Work email
              </label>
              <input
                id="reset-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--ink)] transition-colors focus:border-[var(--accent)] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              <span>{submitting ? "Sending link..." : "Send reset link"}</span>
            </button>
          </form>
        )}

        <p className="mt-6 text-center text-xs text-[var(--ink-muted)]">
          Remembered your password?{" "}
          <Link href="/login" className="font-medium text-[var(--accent)] hover:underline">
            Sign in
          </Link>
        </p>
      </motion.div>
    </main>
  );
}
