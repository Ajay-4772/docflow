"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { adminFetch } from "@/lib/api";

type AuditItem = {
  id: string;
  organization_id: string | null;
  actor_user_id: string | null;
  event_type: string;
  resource_type: string | null;
  ip_address: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
};

export default function AdminAuditPage() {
  const router = useRouter();
  const [events, setEvents] = useState<AuditItem[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function loadAudit(eventType = filter) {
    setError(null);
    const qs = eventType.trim() ? `?event_type=${encodeURIComponent(eventType.trim())}` : "";
    try {
      const rows = await adminFetch<AuditItem[]>(`/api/v1/admin/audit${qs}`);
      setEvents(rows);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load audit log";
      if (msg.includes("401")) {
        router.push("/login");
        return;
      }
      setError(msg);
    }
  }

  useEffect(() => {
    void loadAudit("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[var(--ink)]">Platform Audit Log</h1>
          <p className="text-xs text-[var(--ink-muted)]">
            Global security, login, and administrative events across all tenants.
          </p>
        </div>
        <div className="flex gap-2">
          <input
            type="text"
            placeholder="Filter event_type (e.g. auth.login_failed)"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="w-64 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
          />
          <button
            type="button"
            onClick={() => void loadAudit(filter)}
            className="rounded-lg bg-[var(--accent)] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            Filter
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-[var(--border)] bg-white">
        <table className="min-w-full divide-y divide-[var(--border)] text-left text-xs">
          <thead className="bg-[#fafbfa] text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            <tr>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Event</th>
              <th className="px-4 py-3">Organization</th>
              <th className="px-4 py-3">IP</th>
              <th className="px-4 py-3">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {events.map((ev) => (
              <tr key={ev.id}>
                <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {new Date(ev.created_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5 font-mono font-medium text-[var(--ink)]">
                  {ev.event_type}
                </td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {ev.organization_id ?? "—"}
                </td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {ev.ip_address ?? "—"}
                </td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {ev.metadata ? JSON.stringify(ev.metadata) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
