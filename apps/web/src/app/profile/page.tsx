"use client";

import { motion } from "framer-motion";
import { Loader2, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type UserProfile = {
  user_id: string;
  email: string;
  full_name: string;
  organization_id: string;
  organization_name: string;
  role: string;
};

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwSaving, setPwSaving] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwSavedMsg, setPwSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<UserProfile>("/api/v1/auth/me")
      .then((data) => {
        setProfile(data);
        setFullName(data.full_name);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load profile");
      });
  }, []);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSavedMsg(null);
    setSaving(true);
    try {
      const updated = await apiFetch<UserProfile>("/api/v1/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName }),
      });
      setProfile(updated);
      setFullName(updated.full_name);
      setSavedMsg("Profile updated");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleLogout() {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore if session already cleared
    }
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("vorzon_docs_csrf");
    }
    router.push("/login");
  }

  async function handlePasswordChange(e: FormEvent) {
    e.preventDefault();
    setPwError(null);
    setPwSavedMsg(null);
    if (newPassword !== confirmPassword) {
      setPwError("New passwords do not match");
      return;
    }
    setPwSaving(true);
    try {
      const res = await apiFetch<{ message: string }>("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwSavedMsg(res.message);
    } catch (err) {
      setPwError(err instanceof Error ? err.message : "Failed to update password");
    } finally {
      setPwSaving(false);
    }
  }

  return (
    <motion.main
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      className="mx-auto max-w-xl px-6 py-10"
    >
      <div className="flex items-center justify-between pb-6">
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">Profile</h1>
        <button
          type="button"
          onClick={() => void handleLogout()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-red-600 transition-colors hover:bg-red-50"
        >
          <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Log out</span>
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      {savedMsg && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-[var(--accent-soft)] px-3.5 py-2.5 text-xs font-medium text-[#115e59]">
          {savedMsg}
        </div>
      )}

      {profile && (
        <form onSubmit={handleSave} className="surface-card space-y-5 p-6">
          <div>
            <label htmlFor="profile-name" className="block text-xs font-medium text-[var(--ink)]">
              Full name
            </label>
            <input
              id="profile-name"
              type="text"
              required
              minLength={2}
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="profile-email" className="block text-xs font-medium text-[var(--ink)]">
              Email
            </label>
            <input
              id="profile-email"
              type="email"
              disabled
              value={profile.email}
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-muted)]/60 px-3.5 py-2 text-sm text-[var(--ink-muted)]"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-xs font-medium text-[var(--ink)]">Organization</p>
              <p className="mt-1 text-sm text-[var(--ink-muted)]">{profile.organization_name}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-[var(--ink)]">Role</p>
              <p className="mt-1 font-mono text-sm text-[var(--ink-muted)]">{profile.role}</p>
            </div>
          </div>

          <div className="pt-1">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              <span>{saving ? "Saving" : "Save changes"}</span>
            </button>
          </div>
        </form>
      )}

      {profile && (
        <form onSubmit={handlePasswordChange} className="surface-card mt-6 space-y-4 p-6">
          <div>
            <h2 className="text-sm font-semibold text-[var(--ink)]">Change Password</h2>
            <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
              Update your account password (minimum 10 characters).
            </p>
          </div>

          {pwError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
            >
              {pwError}
            </div>
          )}

          {pwSavedMsg && (
            <div className="rounded-lg border border-emerald-200 bg-[var(--accent-soft)] px-3.5 py-2.5 text-xs font-medium text-[#115e59]">
              {pwSavedMsg}
            </div>
          )}

          <div>
            <label
              htmlFor="current-password"
              className="block text-xs font-medium text-[var(--ink)]"
            >
              Current password
            </label>
            <input
              id="current-password"
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="new-password"
                className="block text-xs font-medium text-[var(--ink)]"
              >
                New password
              </label>
              <input
                id="new-password"
                type="password"
                required
                minLength={10}
                maxLength={128}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>
            <div>
              <label
                htmlFor="confirm-new-password"
                className="block text-xs font-medium text-[var(--ink)]"
              >
                Confirm password
              </label>
              <input
                id="confirm-new-password"
                type="password"
                required
                minLength={10}
                maxLength={128}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>
          </div>

          <div className="pt-1">
            <button
              type="submit"
              disabled={pwSaving}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              {pwSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              <span>{pwSaving ? "Updating..." : "Update password"}</span>
            </button>
          </div>
        </form>
      )}
    </motion.main>
  );
}
