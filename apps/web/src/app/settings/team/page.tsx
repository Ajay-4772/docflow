"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type Member = {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  joined_at: string;
};

type ApiKey = {
  id: string;
  name: string;
  key_prefix: string;
  revoked_at: string | null;
  created_at: string;
  raw_key?: string;
};

type IngestionSettings = {
  enabled: boolean;
  ingestion_email: string | null;
  webhook_path: string;
};

export default function TeamSettingsPage() {
  const [members, setMembers] = useState<Member[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKey[]>([]);
  const [keyName, setKeyName] = useState("");
  const [newRawKey, setNewRawKey] = useState<string | null>(null);
  const [ingestion, setIngestion] = useState<IngestionSettings | null>(null);
  const [copiedEmail, setCopiedEmail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadData() {
    try {
      const [m, k, ing] = await Promise.all([
        apiFetch<Member[]>("/api/v1/orgs/members"),
        apiFetch<ApiKey[]>("/api/v1/api-keys").catch(() => []),
        apiFetch<IngestionSettings>("/api/v1/orgs/current/ingestion").catch(() => null),
      ]);
      setMembers(m);
      setApiKeys(k);
      setIngestion(ing);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load team data");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleCreateKey(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNewRawKey(null);
    try {
      const created = await apiFetch<ApiKey>("/api/v1/api-keys", {
        method: "POST",
        body: JSON.stringify({ name: keyName }),
      });
      setNewRawKey(created.raw_key ?? null);
      setKeyName("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create API key");
    }
  }

  async function handleRevokeKey(id: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/api-keys/${id}`, { method: "DELETE" });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke API key");
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-6 py-10">
      <div className="flex items-center justify-between border-b border-gray-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Team &amp; API Keys</h1>
          <p className="text-sm text-gray-600">Manage organization members and programmatic keys.</p>
        </div>
        <div className="flex gap-3 text-sm">
          <Link href="/audit" className="text-indigo-600 hover:underline">
            Audit Log
          </Link>
          <Link href="/" className="text-gray-600 hover:underline">
            Status
          </Link>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-gray-900">Members</h2>
        <div className="mt-3 overflow-hidden rounded-lg border border-gray-200">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Email</th>
                <th className="px-4 py-2.5">Role</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {members.map((m) => (
                <tr key={m.user_id}>
                  <td className="px-4 py-2.5 font-medium text-gray-900">{m.full_name}</td>
                  <td className="px-4 py-2.5 text-gray-600">{m.email}</td>
                  <td className="px-4 py-2.5">
                    <span className="rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs font-medium text-gray-700">
                      {m.role}
                    </span>
                  </td>
                </tr>
              ))}
              {members.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-4 py-4 text-center text-xs text-gray-500">
                    Sign in to view organization members.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-gray-900">API Keys</h2>
        <form onSubmit={handleCreateKey} className="mt-3 flex gap-2">
          <input
            type="text"
            required
            minLength={2}
            placeholder="Key label (e.g. Tally Sync)"
            value={keyName}
            onChange={(e) => setKeyName(e.target.value)}
            className="flex-1 rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-indigo-600 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-md bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Create Key
          </button>
        </form>

        {newRawKey && (
          <div className="mt-3 rounded border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-900">
            Copy your API key now (shown once): <code className="font-mono">{newRawKey}</code>
          </div>
        )}

        <div className="mt-4 overflow-hidden rounded-lg border border-gray-200">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Prefix</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {apiKeys.map((k) => (
                <tr key={k.id}>
                  <td className="px-4 py-2.5 font-medium text-gray-900">{k.name}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-gray-600">{k.key_prefix}...</td>
                  <td className="px-4 py-2.5 text-xs">
                    {k.revoked_at ? (
                      <span className="text-red-600">Revoked</span>
                    ) : (
                      <span className="text-emerald-700">Active</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {!k.revoked_at && (
                      <button
                        type="button"
                        onClick={() => void handleRevokeKey(k.id)}
                        className="text-xs font-medium text-red-600 hover:underline"
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {ingestion && (
        <section className="rounded-lg border border-gray-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-gray-800">
                Email-to-Inbox Ingestion
              </h2>
              <p className="mt-0.5 text-xs text-gray-500">
                Forward supplier invoice PDFs/images to your dedicated inbox address to auto-queue OCR &amp; extraction.
              </p>
            </div>
            <button
              type="button"
              onClick={async () => {
                setError(null);
                try {
                  const res = await apiFetch<IngestionSettings>(
                    "/api/v1/orgs/current/ingestion/toggle",
                    {
                      method: "POST",
                      body: JSON.stringify({ enabled: !ingestion.enabled }),
                    },
                  );
                  setIngestion(res);
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Failed to update ingestion");
                }
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                ingestion.enabled
                  ? "bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
                  : "border border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
              }`}
            >
              {ingestion.enabled ? "Enabled (Disable)" : "Disabled (Enable)"}
            </button>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <input
              type="text"
              readOnly
              value={ingestion.ingestion_email ?? "Not generated yet"}
              className="flex-1 rounded-md border border-gray-200 bg-gray-50 px-3 py-1.5 font-mono text-xs text-gray-800"
            />
            {ingestion.ingestion_email && (
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard.writeText(ingestion.ingestion_email!);
                  setCopiedEmail(true);
                  setTimeout(() => setCopiedEmail(false), 1500);
                }}
                className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
              >
                {copiedEmail ? "Copied!" : "Copy Address"}
              </button>
            )}
            <button
              type="button"
              onClick={async () => {
                setError(null);
                try {
                  const res = await apiFetch<IngestionSettings>(
                    "/api/v1/orgs/current/ingestion/rotate",
                    { method: "POST" },
                  );
                  setIngestion(res);
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Failed to rotate token");
                }
              }}
              className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800"
            >
              {ingestion.ingestion_email ? "Rotate Address" : "Generate Address"}
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
