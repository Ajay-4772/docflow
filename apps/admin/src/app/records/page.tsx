"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

interface OrgOption {
  id: string;
  name: string;
  slug: string;
}

type RecordTarget = "documents" | "usage_records" | "invitations" | "api_keys";

const TARGET_OPTIONS: { value: RecordTarget; label: string; description: string }[] = [
  {
    value: "documents",
    label: "Documents & Extraction Records",
    description:
      "Deletes matching documents, OCR pages, extracted fields, line items, validation results, and stored files.",
  },
  {
    value: "usage_records",
    label: "Monthly Usage Records",
    description: "Clears monthly page & LLM cost counters for the selected filter.",
  },
  {
    value: "invitations",
    label: "Team Invitations",
    description: "Deletes pending or historical workspace invitations.",
  },
  {
    value: "api_keys",
    label: "API Keys",
    description: "Deletes organization API keys matching the filter.",
  },
];

const DOC_STATUSES = [
  "",
  "UPLOADED",
  "QUEUED",
  "PROCESSING",
  "NEEDS_REVIEW",
  "APPROVED",
  "REJECTED",
  "FAILED",
];

export default function AdminRecordsPage() {
  const router = useRouter();
  const [orgs, setOrgs] = useState<OrgOption[]>([]);
  const [target, setTarget] = useState<RecordTarget>("documents");
  const [organizationId, setOrganizationId] = useState("");
  const [docStatus, setDocStatus] = useState("");
  const [olderThanDays, setOlderThanDays] = useState("");
  const [confirmText, setConfirmText] = useState("");

  const [previewCount, setPreviewCount] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultMsg, setResultMsg] = useState<string | null>(null);

  useEffect(() => {
    adminFetch<OrgOption[]>("/api/v1/admin/organizations")
      .then((data) => setOrgs(data))
      .catch((err) => {
        if (err instanceof AdminApiError && err.status === 401) {
          router.replace("/login");
        }
      });
  }, [router]);

  function buildPayload() {
    return {
      target,
      organization_id: organizationId || null,
      doc_status: target === "documents" && docStatus ? docStatus : null,
      older_than_days: olderThanDays.trim() ? Number(olderThanDays) : null,
    };
  }

  async function handlePreview() {
    setBusy(true);
    setError(null);
    setResultMsg(null);
    try {
      const res = await adminFetch<{ target: string; matching_count: number }>(
        "/api/v1/admin/records/preview",
        {
          method: "POST",
          body: JSON.stringify(buildPayload()),
        },
      );
      setPreviewCount(res.matching_count);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to preview records");
    } finally {
      setBusy(false);
    }
  }

  async function handleClear() {
    setBusy(true);
    setError(null);
    setResultMsg(null);
    try {
      const res = await adminFetch<{ target: string; deleted_count: number }>(
        "/api/v1/admin/records/clear",
        {
          method: "POST",
          body: JSON.stringify({
            ...buildPayload(),
            confirm_text: confirmText,
          }),
        },
      );
      setResultMsg(`Cleared ${res.deleted_count} record(s) from ${res.target}.`);
      setConfirmText("");
      setPreviewCount(0);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to clear records");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#145334]">
          Data &amp; Maintenance
        </p>
        <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-tight text-[#111827]">
          Database Records Cleanup
        </h1>
        <p className="mt-1 text-sm text-[#6b7280]">
          Selectively preview and clear database records by table, organization, status, or age.
        </p>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
        <strong>Compliance Notice:</strong> Deletions are permanent. The{" "}
        <code className="font-mono">audit_events</code> table is cryptographically append-only and
        is always preserved—every cleanup action is recorded in the Audit Log.
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {resultMsg && (
        <div className="rounded-xl border border-[#bbf7d0] bg-[#eaf4ee] px-4 py-3 text-sm font-medium text-[#145334]">
          {resultMsg}
        </div>
      )}

      <div className="rounded-2xl border border-[#e5e9e4] bg-white p-6 space-y-6">
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-[#6b7280]">
            1. Select Target Table
          </label>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {TARGET_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setTarget(opt.value);
                  setPreviewCount(null);
                }}
                className={`rounded-xl border p-4 text-left transition ${
                  target === opt.value
                    ? "border-[#145334] bg-[#eaf4ee]/60"
                    : "border-[#e5e9e4] bg-[#fcfdfc] hover:bg-[#f5f7f4]"
                }`}
              >
                <p className="text-sm font-semibold text-[#111827]">{opt.label}</p>
                <p className="mt-1 text-xs text-[#6b7280]">{opt.description}</p>
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 border-t border-[#ecefe9] pt-5">
          <div>
            <label htmlFor="filter-org" className="block text-xs font-medium text-[#374151]">
              Organization (optional)
            </label>
            <select
              id="filter-org"
              value={organizationId}
              onChange={(e) => {
                setOrganizationId(e.target.value);
                setPreviewCount(null);
              }}
              className="mt-1.5 w-full rounded-lg border border-[#d9dfd8] bg-white px-3 py-2 text-sm text-[#111827]"
            >
              <option value="">All organizations</option>
              {orgs.map((org) => (
                <option key={org.id} value={org.id}>
                  {org.name} ({org.slug})
                </option>
              ))}
            </select>
          </div>

          {target === "documents" && (
            <div>
              <label htmlFor="filter-status" className="block text-xs font-medium text-[#374151]">
                Document Status (optional)
              </label>
              <select
                id="filter-status"
                value={docStatus}
                onChange={(e) => {
                  setDocStatus(e.target.value);
                  setPreviewCount(null);
                }}
                className="mt-1.5 w-full rounded-lg border border-[#d9dfd8] bg-white px-3 py-2 text-sm text-[#111827]"
              >
                <option value="">All statuses</option>
                {DOC_STATUSES.filter(Boolean).map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label htmlFor="filter-age" className="block text-xs font-medium text-[#374151]">
              Older than (days, optional)
            </label>
            <input
              id="filter-age"
              type="number"
              min={0}
              max={3650}
              placeholder="0 or blank = all"
              value={olderThanDays}
              onChange={(e) => {
                setOlderThanDays(e.target.value);
                setPreviewCount(null);
              }}
              className="mt-1.5 w-full rounded-lg border border-[#d9dfd8] bg-white px-3 py-2 text-sm text-[#111827]"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#ecefe9] pt-5">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handlePreview()}
            className="rounded-lg border border-[#d9dfd8] bg-white px-4 py-2 text-sm font-medium text-[#111827] hover:bg-[#f5f7f4] disabled:opacity-50"
          >
            Preview Matching Records
          </button>

          {previewCount !== null && (
            <div className="text-sm text-[#374151]">
              Matching records:{" "}
              <strong className="font-mono text-base text-[#145334]">
                {previewCount.toLocaleString()}
              </strong>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-red-200 bg-red-50/40 p-4 space-y-3">
          <p className="text-xs font-medium text-red-900">
            Type <code className="rounded bg-white px-1.5 py-0.5 font-mono">CLEAR</code> to
            permanently delete the matching records above.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <input
              type="text"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="Type CLEAR"
              className="w-full sm:w-48 rounded-lg border border-red-200 bg-white px-3 py-2 font-mono text-sm text-[#111827] outline-none focus:border-red-500"
            />
            <button
              type="button"
              disabled={busy || confirmText.trim() !== "CLEAR"}
              onClick={() => void handleClear()}
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              {busy ? "Clearing..." : "Clear Selected Records"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
