"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

interface AuditItem {
  id: string;
  organization_id: string | null;
  actor_user_id: string | null;
  event_type: string;
  resource_type: string | null;
  ip_address: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

function getEventBadgeStyle(eventType: string): { pill: string; dot: string } {
  const lower = eventType.toLowerCase();
  if (lower.includes("failed") || lower.includes("blocked") || lower.includes("error")) {
    return { pill: "bg-red-50 text-red-700", dot: "bg-red-600" };
  }
  if (lower.startsWith("admin.")) {
    return { pill: "bg-[#eaf4ee] text-[#145334]", dot: "bg-[#16a34a]" };
  }
  return { pill: "bg-[#f3f4f6] text-[#374151]", dot: "bg-[#6b7280]" };
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

export default function AdminAuditPage() {
  const router = useRouter();
  const [items, setItems] = useState<AuditItem[]>([]);
  const [eventFilter, setEventFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadAudit(filterValue?: string) {
    setLoading(true);
    setError(null);
    const query = filterValue?.trim()
      ? `?event_type=${encodeURIComponent(filterValue.trim())}`
      : "";
    try {
      const data = await adminFetch<AuditItem[]>(`/api/v1/admin/audit${query}`);
      setItems(data);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load audit log");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAudit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleFilterSubmit(e: FormEvent) {
    e.preventDefault();
    loadAudit(eventFilter);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#145334]">
            Security &amp; Compliance
          </p>
          <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-tight text-[#111827]">
            Platform Audit Log
          </h1>
          <p className="mt-1 text-sm text-[#6b7280]">
            Immutable record of sensitive platform activity.
          </p>
        </div>

        <form onSubmit={handleFilterSubmit} className="flex w-full sm:w-auto items-center gap-2">
          <div className="relative flex-1 sm:w-72">
            <svg
              width="15"
              height="15"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[#9ca3af]"
            >
              <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" />
              <path
                d="M10.5 10.5L13.5 13.5"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
            <input
              type="text"
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
              placeholder="Filter event_type, e.g. auth.login_failed"
              className="w-full rounded-xl border border-[#e5e9e4] bg-white py-2.5 pl-9 pr-3.5 text-sm text-[#111827] placeholder-[#9ca3af] outline-none transition focus:border-[#145334] focus:ring-2 focus:ring-[#145334]/15"
            />
          </div>
          <button
            type="submit"
            className="rounded-xl bg-[#145334] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#0f4229]"
          >
            Filter
          </button>
        </form>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-64 animate-pulse rounded-2xl border border-[#e5e9e4] bg-white" />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-[#e5e9e4] bg-white">
          <div className="flex items-center justify-between border-b border-[#ecefe9] px-6 py-3.5 text-xs text-[#6b7280]">
            <span>
              <strong className="font-semibold text-[#111827]">{items.length}</strong>{" "}
              {items.length === 1 ? "event" : "events"}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#16a34a]" />
              <span>Live audit stream</span>
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#ecefe9] text-sm">
              <thead className="bg-[#f8faf7] text-left text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                <tr>
                  <th className="px-6 py-3.5">Time</th>
                  <th className="px-4 py-3.5">Event</th>
                  <th className="px-4 py-3.5">Organization ID</th>
                  <th className="px-4 py-3.5">IP Address</th>
                  <th className="px-6 py-3.5">Metadata JSON</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ecefe9] bg-white">
                {items.map((item) => {
                  const badge = getEventBadgeStyle(item.event_type);
                  return (
                    <tr key={item.id} className="hover:bg-[#fafbf9] transition-colors">
                      <td className="px-6 py-3.5 whitespace-nowrap font-mono text-xs text-[#6b7280]">
                        {formatTimestamp(item.created_at)}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${badge.pill}`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${badge.dot}`} />
                          {item.event_type}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap font-mono text-xs text-[#6b7280]">
                        {item.organization_id ?? "—"}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap font-mono text-xs text-[#6b7280]">
                        {item.ip_address ?? "—"}
                      </td>
                      <td className="px-6 py-3.5">
                        <code className="inline-block max-w-md truncate rounded-md border border-[#ecefe9] bg-[#f8faf7] px-2.5 py-1 font-mono text-xs text-[#374151]">
                          {JSON.stringify(item.metadata)}
                        </code>
                      </td>
                    </tr>
                  );
                })}
                {items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-6 py-10 text-center text-sm text-[#6b7280]">
                      No audit events found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
