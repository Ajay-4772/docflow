"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type AuditEvent = {
  id: string;
  event_type: string;
  resource_type: string | null;
  ip_address: string | null;
  created_at: string;
};

export default function AuditLogPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<AuditEvent[]>("/api/v1/audit-events")
      .then(setEvents)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load audit log"));
  }, []);

  return (
    <main className="mx-auto max-w-4xl px-6 py-10">
      <div className="flex items-center justify-between border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Audit Log</h1>
          <p className="text-sm text-gray-600">Append-only record of organization security events.</p>
        </div>
        <Link href="/settings/team" className="text-sm text-indigo-600 hover:underline">
          Team &amp; API Keys
        </Link>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="mt-6 overflow-hidden rounded-lg border border-gray-200">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr>
              <th className="px-4 py-2.5">Timestamp (UTC)</th>
              <th className="px-4 py-2.5">Event</th>
              <th className="px-4 py-2.5">Resource</th>
              <th className="px-4 py-2.5">IP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {events.map((ev) => (
              <tr key={ev.id}>
                <td className="px-4 py-2.5 font-mono text-xs text-gray-600">{ev.created_at}</td>
                <td className="px-4 py-2.5 font-medium text-gray-900">{ev.event_type}</td>
                <td className="px-4 py-2.5 text-xs text-gray-600">{ev.resource_type ?? "—"}</td>
                <td className="px-4 py-2.5 font-mono text-xs text-gray-500">
                  {ev.ip_address ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
