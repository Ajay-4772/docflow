"use client";

import { useEffect, useState } from "react";

type CheckResult = {
  ok: boolean;
  detail: string;
};

type ReadyResponse = {
  status: "ready" | "degraded";
  checks: {
    postgres: CheckResult;
    redis: CheckResult;
    storage: CheckResult;
  };
};

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function SystemHealthPanel() {
  const [data, setData] = useState<ReadyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function fetchReady() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/ready`, { cache: "no-store" });
      const json = (await res.json()) as ReadyResponse;
      setData(json);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach API");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void fetchReady();
  }, []);

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              loading
                ? "bg-gray-400"
                : data?.status === "ready"
                  ? "bg-emerald-600"
                  : "bg-red-600"
            }`}
          />
          <span className="text-sm font-medium text-gray-900">
            {loading
              ? "Checking API readiness..."
              : error
                ? "API unreachable"
                : data?.status === "ready"
                  ? "All backend dependencies ready"
                  : "Backend degraded"}
          </span>
        </div>
        <button
          type="button"
          onClick={() => void fetchReady()}
          className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-indigo-600"
        >
          Refresh
        </button>
      </div>

      {error && (
        <p className="mt-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error} (endpoint: {API_BASE}/api/v1/ready)
        </p>
      )}

      {data && (
        <dl className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          {(["postgres", "redis", "storage"] as const).map((key) => {
            const item = data.checks[key];
            return (
              <div key={key} className="rounded-md border border-gray-200 p-3">
                <dt className="text-xs font-medium uppercase text-gray-500">{key}</dt>
                <dd
                  className={`mt-1 text-sm font-semibold ${
                    item.ok ? "text-emerald-700" : "text-red-700"
                  }`}
                >
                  {item.ok ? "Healthy" : "Unavailable"}
                </dd>
                {!item.ok && (
                  <p className="mt-1 truncate text-xs text-gray-500" title={item.detail}>
                    {item.detail}
                  </p>
                )}
              </div>
            );
          })}
        </dl>
      )}
    </div>
  );
}
