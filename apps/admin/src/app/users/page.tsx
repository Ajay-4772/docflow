"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AdminApiError, adminFetch } from "@/lib/api";

interface UserMembership {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  role: string;
}

interface AdminUserSummary {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  document_count: number;
  memberships: UserMembership[];
}

interface AdminUserDetail extends AdminUserSummary {
  updated_at: string;
  recent_documents: {
    id: string;
    original_filename: string;
    status: string;
    organization_id: string;
    created_at: string;
  }[];
  recent_audit_events: {
    id: string;
    event_type: string;
    organization_id: string | null;
    ip_address: string | null;
    created_at: string;
    metadata: Record<string, unknown> | null;
  }[];
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return name.slice(0, 2).toUpperCase() || "US";
}

function formatDate(iso: string | null): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function AdminUsersPage() {
  const router = useRouter();
  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [selectedUser, setSelectedUser] = useState<AdminUserDetail | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [resetLink, setResetLink] = useState<string | null>(null);
  const [copiedResetLink, setCopiedResetLink] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<AdminUserSummary | null>(null);

  async function loadUsers(query = search) {
    setLoading(true);
    setError(null);
    const qs = query.trim() ? `?search=${encodeURIComponent(query.trim())}` : "";
    try {
      const data = await adminFetch<AdminUserSummary[]>(`/api/v1/admin/users${qs}`);
      setUsers(data);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function inspectUser(userId: string) {
    setInspectLoading(true);
    setResetLink(null);
    setError(null);
    try {
      const detail = await adminFetch<AdminUserDetail>(`/api/v1/admin/users/${userId}`);
      setSelectedUser(detail);
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to inspect user");
    } finally {
      setInspectLoading(false);
    }
  }

  async function toggleUserActive(user: AdminUserDetail) {
    setActionBusy(true);
    setError(null);
    try {
      const updated = await adminFetch<AdminUserSummary>(`/api/v1/admin/users/${user.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      setSelectedUser((prev) => (prev ? { ...prev, is_active: updated.is_active } : null));
      setUsers((prev) => prev.map((u) => (u.id === user.id ? updated : u)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update user");
    } finally {
      setActionBusy(false);
    }
  }

  async function generateResetLink(userId: string) {
    setActionBusy(true);
    setError(null);
    setCopiedResetLink(false);
    try {
      const res = await adminFetch<{ reset_url: string }>(
        `/api/v1/admin/users/${userId}/reset-link`,
        { method: "POST" },
      );
      setResetLink(res.reset_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate reset link");
    } finally {
      setActionBusy(false);
    }
  }

  async function copyResetLink() {
    if (!resetLink) return;
    await navigator.clipboard.writeText(resetLink);
    setCopiedResetLink(true);
    setTimeout(() => setCopiedResetLink(false), 2000);
  }

  async function confirmDeleteUser() {
    if (!deleteTarget) return;
    setActionBusy(true);
    setError(null);
    try {
      await adminFetch<{ deleted_user_id: string; email: string }>(
        `/api/v1/admin/users/${deleteTarget.id}`,
        { method: "DELETE" },
      );
      setUsers((prev) => prev.filter((u) => u.id !== deleteTarget.id));
      if (selectedUser?.id === deleteTarget.id) {
        setSelectedUser(null);
      }
      setDeleteTarget(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete user");
    } finally {
      setActionBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#145334]">
            Identity &amp; Access
          </p>
          <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-tight text-[#111827]">
            Users
          </h1>
          <p className="mt-1 text-sm text-[#6b7280]">
            Inspect user activity, memberships, password resets, or remove accounts.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void loadUsers(search);
          }}
          className="flex items-center gap-2"
        >
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or email"
            className="w-full sm:w-64 rounded-xl border border-[#e5e9e4] bg-white px-3.5 py-2.5 text-sm text-[#111827] placeholder-[#9ca3af] outline-none focus:border-[#145334]"
          />
          <button
            type="submit"
            className="rounded-xl bg-[#145334] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#0f4229]"
          >
            Search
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
              <strong className="font-semibold text-[#111827]">{users.length}</strong>{" "}
              {users.length === 1 ? "user" : "users"}
            </span>
            <span>Platform directory</span>
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#ecefe9] text-sm">
              <thead className="bg-[#f8faf7] text-left text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                <tr>
                  <th className="px-6 py-3.5">User</th>
                  <th className="px-4 py-3.5">Organizations &amp; Roles</th>
                  <th className="px-4 py-3.5">Docs</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Last Login</th>
                  <th className="px-6 py-3.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ecefe9] bg-white">
                {users.map((user) => (
                  <tr key={user.id} className="hover:bg-[#fafbf9] transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eaf4ee] text-xs font-semibold text-[#145334]">
                          {getInitials(user.full_name)}
                        </span>
                        <div>
                          <p className="font-medium text-[#111827]">{user.full_name}</p>
                          <p className="text-xs text-[#6b7280]">{user.email}</p>
                        </div>
                      </div>
                    </td>

                    <td className="px-4 py-4">
                      {user.memberships.length === 0 ? (
                        <span className="text-xs text-[#9ca3af]">No organization</span>
                      ) : (
                        <div className="flex flex-wrap gap-1.5">
                          {user.memberships.map((m) => (
                            <span
                              key={`${user.id}-${m.organization_id}`}
                              className="inline-flex items-center gap-1 rounded-md border border-[#ecefe9] bg-[#f8faf7] px-2 py-0.5 text-xs text-[#374151]"
                            >
                              <span className="font-medium">{m.organization_name}</span>
                              <span className="font-mono text-[10px] text-[#145334]">
                                ({m.role})
                              </span>
                            </span>
                          ))}
                        </div>
                      )}
                    </td>

                    <td className="px-4 py-4 font-mono text-xs text-[#111827]">
                      {user.document_count}
                    </td>

                    <td className="px-4 py-4">
                      {user.is_active ? (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eaf4ee] px-2.5 py-1 text-xs font-medium text-[#145334]">
                          <span className="h-1.5 w-1.5 rounded-full bg-[#16a34a]" />
                          Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">
                          <span className="h-1.5 w-1.5 rounded-full bg-red-600" />
                          Suspended
                        </span>
                      )}
                    </td>

                    <td className="px-4 py-4 text-xs text-[#6b7280]">
                      {formatDate(user.last_login_at)}
                    </td>

                    <td className="px-6 py-4">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void inspectUser(user.id)}
                          className="rounded-lg border border-[#e5e9e4] bg-white px-2.5 py-1.5 text-xs font-medium text-[#374151] hover:bg-[#f5f7f4]"
                        >
                          Inspect
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(user)}
                          className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100"
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {users.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-10 text-center text-sm text-[#6b7280]">
                      No users found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* User Inspection Drawer */}
      {(selectedUser || inspectLoading) && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30">
          <div className="h-full w-full max-w-xl overflow-y-auto bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between border-b border-[#ecefe9] pb-4">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#145334]">
                  User Inspector
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[#111827]">
                  {selectedUser?.full_name ?? "Loading..."}
                </h2>
                <p className="text-xs text-[#6b7280]">{selectedUser?.email}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedUser(null)}
                className="rounded-lg border border-[#e5e9e4] px-2.5 py-1 text-xs font-medium text-[#6b7280] hover:text-[#111827]"
              >
                Close
              </button>
            </div>

            {selectedUser && (
              <div className="mt-5 space-y-6 text-xs">
                <div className="grid grid-cols-2 gap-3 rounded-xl border border-[#ecefe9] bg-[#f8faf7] p-4">
                  <div>
                    <p className="text-[#6b7280]">User ID</p>
                    <p className="mt-0.5 font-mono text-[11px] text-[#111827] break-all">
                      {selectedUser.id}
                    </p>
                  </div>
                  <div>
                    <p className="text-[#6b7280]">Documents Uploaded</p>
                    <p className="mt-0.5 font-semibold text-[#111827]">
                      {selectedUser.document_count}
                    </p>
                  </div>
                  <div>
                    <p className="text-[#6b7280]">Created</p>
                    <p className="mt-0.5 text-[#111827]">{formatDate(selectedUser.created_at)}</p>
                  </div>
                  <div>
                    <p className="text-[#6b7280]">Last Login</p>
                    <p className="mt-0.5 text-[#111827]">{formatDate(selectedUser.last_login_at)}</p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void toggleUserActive(selectedUser)}
                    className={`rounded-lg border px-3 py-1.5 font-medium disabled:opacity-50 ${
                      selectedUser.is_active
                        ? "border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100"
                        : "border-[#bbf7d0] bg-[#eaf4ee] text-[#145334] hover:bg-[#dcfce7]"
                    }`}
                  >
                    {selectedUser.is_active ? "Suspend Account" : "Reactivate Account"}
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void generateResetLink(selectedUser.id)}
                    className="rounded-lg border border-[#e5e9e4] bg-white px-3 py-1.5 font-medium text-[#111827] hover:bg-[#f5f7f4] disabled:opacity-50"
                  >
                    Generate Password Reset Link
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => setDeleteTarget(selectedUser)}
                    className="rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
                  >
                    Delete User
                  </button>
                </div>

                {resetLink && (
                  <div className="rounded-xl border border-[#bbf7d0] bg-[#eaf4ee] p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-semibold text-[#145334]">
                        One-Time Password Reset URL (valid 30 min):
                      </p>
                      <button
                        type="button"
                        onClick={() => void copyResetLink()}
                        className="rounded-md border border-[#145334]/20 bg-white px-2.5 py-1 text-[11px] font-medium text-[#145334] hover:bg-[#f8faf7]"
                      >
                        {copiedResetLink ? "Copied!" : "Copy Link"}
                      </button>
                    </div>
                    <p className="break-all font-mono text-[11px] text-[#111827]">{resetLink}</p>
                  </div>
                )}

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-[#6b7280]">
                    Organization Memberships ({selectedUser.memberships.length})
                  </h3>
                  <div className="mt-2 space-y-2">
                    {selectedUser.memberships.map((m) => (
                      <div
                        key={m.organization_id}
                        className="flex items-center justify-between rounded-lg border border-[#ecefe9] px-3 py-2"
                      >
                        <div>
                          <p className="font-medium text-[#111827]">{m.organization_name}</p>
                          <p className="font-mono text-[11px] text-[#6b7280]">{m.organization_slug}</p>
                        </div>
                        <span className="rounded-full bg-[#eaf4ee] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#145334]">
                          {m.role}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-[#6b7280]">
                    Recent Documents ({selectedUser.recent_documents.length})
                  </h3>
                  {selectedUser.recent_documents.length === 0 ? (
                    <p className="mt-2 text-[#9ca3af]">No documents uploaded by this user.</p>
                  ) : (
                    <ul className="mt-2 divide-y divide-[#ecefe9] rounded-lg border border-[#ecefe9]">
                      {selectedUser.recent_documents.map((doc) => (
                        <li key={doc.id} className="flex items-center justify-between px-3 py-2">
                          <span className="truncate font-medium text-[#111827]">
                            {doc.original_filename}
                          </span>
                          <span className="ml-2 shrink-0 rounded bg-[#f3f4f6] px-2 py-0.5 font-mono text-[10px]">
                            {doc.status}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <h3 className="font-semibold uppercase tracking-wider text-[#6b7280]">
                    Recent Audit Events ({selectedUser.recent_audit_events.length})
                  </h3>
                  {selectedUser.recent_audit_events.length === 0 ? (
                    <p className="mt-2 text-[#9ca3af]">No audit events recorded for this user.</p>
                  ) : (
                    <ul className="mt-2 divide-y divide-[#ecefe9] rounded-lg border border-[#ecefe9]">
                      {selectedUser.recent_audit_events.map((ev) => (
                        <li key={ev.id} className="px-3 py-2">
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-medium text-[#111827]">
                              {ev.event_type}
                            </span>
                            <span className="text-[11px] text-[#9ca3af]">
                              {formatDate(ev.created_at)}
                            </span>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl border border-[#e5e9e4] bg-white p-6 shadow-xl">
            <h2 className="text-lg font-semibold text-[#111827]">Delete User Account</h2>
            <p className="mt-2 text-sm text-[#4b5563]">
              Are you sure you want to permanently delete{" "}
              <strong className="text-[#111827]">{deleteTarget.email}</strong>? Their memberships,
              API keys, and invitations will be removed. Immutable audit logs will be preserved.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                disabled={actionBusy}
                onClick={() => setDeleteTarget(null)}
                className="rounded-lg border border-[#e5e9e4] bg-white px-3.5 py-2 text-xs font-medium text-[#374151] hover:bg-[#f5f7f4]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={actionBusy}
                onClick={() => void confirmDeleteUser()}
                className="rounded-lg bg-red-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50"
              >
                {actionBusy ? "Deleting..." : "Delete User"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
