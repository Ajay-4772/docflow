"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

export default function AdminLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await adminFetch<{ email: string; role: string }>("/api/v1/admin/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      router.push("/");
      router.refresh();
    } catch (err) {
      if (err instanceof AdminApiError) {
        setError(err.message);
      } else {
        setError("Failed to connect to Vorzon Docs API");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-[430px] rounded-2xl border border-[#e5e9e4] bg-white px-8 py-9 shadow-[0_8px_30px_rgba(15,23,42,0.04)]">
        <div className="flex flex-col items-center text-center">
          <div className="relative flex h-12 w-12 items-center justify-center rounded-xl bg-[#145334] text-base font-semibold text-white">
            VD
            <span className="absolute -bottom-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full border border-[#e5e9e4] bg-white text-[#145334] shadow-sm">
              <svg width="11" height="11" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="M10 2.5L4 5v4.5c0 3.7 2.55 7.05 6 8 3.45-.95 6-4.3 6-8V5l-6-2.5Z"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinejoin="round"
                />
                <path
                  d="M7.75 10l1.5 1.5 3-3"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
          </div>

          <h1 className="mt-5 text-2xl font-semibold tracking-tight text-[#111827]">
            Super Admin Sign In
          </h1>
          <p className="mt-2 text-xs leading-relaxed text-[#6b7280] max-w-[300px]">
            Sign in to monitor organizations, quotas, and platform security.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="mt-7 space-y-4">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
              {error}
            </div>
          )}

          <div>
            <label htmlFor="admin-email" className="block text-xs font-medium text-[#374151]">
              Email address
            </label>
            <input
              id="admin-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@vorzondocs.in"
              className="mt-1.5 w-full rounded-lg border border-[#d9dfd8] bg-white px-3.5 py-2.5 text-sm text-[#111827] placeholder-[#9ca3af] outline-none transition focus:border-[#145334] focus:ring-2 focus:ring-[#145334]/15"
            />
          </div>

          <div>
            <label htmlFor="admin-password" className="block text-xs font-medium text-[#374151]">
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="admin-password"
                type={showPassword ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="w-full rounded-lg border border-[#d9dfd8] bg-white px-3.5 py-2.5 pr-10 text-sm text-[#111827] placeholder-[#9ca3af] outline-none transition focus:border-[#145334] focus:ring-2 focus:ring-[#145334]/15"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#6b7280] hover:text-[#111827]"
              >
                {showPassword ? (
                  <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                    <path
                      d="M3 3l14 14M8.5 8.5A2.12 2.12 0 0 0 11.5 11.5M6.1 6.1C4.3 7.2 3 8.9 2.5 10c1 2.2 4 5 7.5 5 1.3 0 2.6-.4 3.7-1M9.2 5.1c.3 0 .5-.1.8-.1 3.5 0 6.5 2.8 7.5 5-.4.9-1.1 2-2.1 2.9"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                ) : (
                  <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                    <path
                      d="M2.5 10C3.5 7.8 6.5 5 10 5s6.5 2.8 7.5 5c-1 2.2-4 5-7.5 5s-6.5-2.8-7.5-5Z"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinejoin="round"
                    />
                    <circle cx="10" cy="10" r="2.2" stroke="currentColor" strokeWidth="1.5" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg bg-[#145334] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#0f4229] disabled:opacity-60"
          >
            <span>{submitting ? "Signing in..." : "Sign In"}</span>
            {!submitting && (
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M3.5 8h9M8.5 4l4 4-4 4"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
          </button>
        </form>

        <div className="mt-6 border-t border-[#ecefe9] pt-5 flex items-center justify-center gap-1.5 text-[11px] text-[#6b7280]">
          <svg width="13" height="13" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path
              d="M10 2.5L4 5v4.5c0 3.7 2.55 7.05 6 8 3.45-.95 6-4.3 6-8V5l-6-2.5Z"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
            <path
              d="M7.75 10l1.5 1.5 3-3"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span>Restricted to authorized Vorzon Docs administrators</span>
        </div>
      </div>

      <p className="mt-5 text-[11px] text-[#9ca3af]">
        Vorzon Docs Control Plane · Secured access
      </p>
    </div>
  );
}
