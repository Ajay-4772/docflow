"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { adminFetch } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/organizations", label: "Organizations" },
  { href: "/users", label: "Users" },
  { href: "/records", label: "Records" },
  { href: "/audit", label: "Audit Log" },
] as const;

interface AdminMeResponse {
  email: string;
  role: string;
}

function getPageTitle(pathname: string): string {
  if (pathname === "/organizations") return "Organizations";
  if (pathname === "/users") return "Users";
  if (pathname === "/records") return "Database Records";
  if (pathname === "/audit") return "Audit Log";
  return "Overview";
}

function getInitials(email: string | null): string {
  if (!email) return "SA";
  const local = email.split("@")[0] ?? "";
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return local.slice(0, 2).toUpperCase() || "SA";
}

function NavIcon({ href, active }: { href: string; active: boolean }) {
  const stroke = active ? "#145334" : "#64748b";
  if (href === "/") {
    return (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <rect x="2" y="2" width="5" height="5" rx="1" stroke={stroke} strokeWidth="1.4" />
        <rect x="9" y="2" width="5" height="5" rx="1" stroke={stroke} strokeWidth="1.4" />
        <rect x="2" y="9" width="5" height="5" rx="1" stroke={stroke} strokeWidth="1.4" />
        <rect x="9" y="9" width="5" height="5" rx="1" stroke={stroke} strokeWidth="1.4" />
      </svg>
    );
  }
  if (href === "/organizations") {
    return (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M2.5 14V3.5C2.5 2.95 2.95 2.5 3.5 2.5H9.5C10.05 2.5 10.5 2.95 10.5 3.5V14M10.5 6.5H12.5C13.05 6.5 13.5 6.95 13.5 7.5V14M1.5 14H14.5M5 5.5H6M7.5 5.5H8.5M5 8H6M7.5 8H8.5M5 10.5H6M7.5 10.5H8.5"
          stroke={stroke}
          strokeWidth="1.4"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  if (href === "/users") {
    return (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <circle cx="6" cy="5.5" r="2.25" stroke={stroke} strokeWidth="1.4" />
        <path
          d="M2 13c0-2 1.8-3.25 4-3.25s4 1.25 4 3.25M11 4.5a2 2 0 0 1 0 3.5M14 13c0-1.5-1.1-2.6-2.5-3"
          stroke={stroke}
          strokeWidth="1.4"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  if (href === "/records") {
    return (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <ellipse cx="8" cy="4" rx="5" ry="2" stroke={stroke} strokeWidth="1.4" />
        <path
          d="M3 4v8c0 1.1 2.24 2 5 2s5-.9 5-2V4M3 8c0 1.1 2.24 2 5 2s5-.9 5-2"
          stroke={stroke}
          strokeWidth="1.4"
        />
      </svg>
    );
  }
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M3 8a5 5 0 1 1 1.46 3.54M3 5.5V8h2.5M8 5.25V8l2 1.25"
        stroke={stroke}
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function ShieldIcon({ className = "h-4 w-4 text-[#145334]" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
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
  );
}

export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [adminEmail, setAdminEmail] = useState<string | null>(null);
  const [adminRole, setAdminRole] = useState<string>("super_admin");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const isLoginPage = pathname === "/login";

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (isLoginPage) return;
    let active = true;
    adminFetch<AdminMeResponse>("/api/v1/admin/me")
      .then((me) => {
        if (!active) return;
        setAdminEmail(me.email);
        setAdminRole(me.role || "super_admin");
      })
      .catch(() => {
        if (!active) return;
        router.replace("/login");
      });
    return () => {
      active = false;
    };
  }, [isLoginPage, router]);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await adminFetch<{ logged_out: boolean }>("/api/v1/admin/logout", {
        method: "POST",
      });
    } finally {
      setLoggingOut(false);
      router.push("/login");
      router.refresh();
    }
  }

  if (isLoginPage) {
    return (
      <div className="min-h-screen bg-[#f6f8f6] text-[#111827] flex flex-col">
        <header className="h-16 border-b border-[#e5e9e4] bg-white px-6 flex items-center justify-between">
          <Link href="/login" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#145334] text-xs font-semibold text-white">
              Df
            </span>
            <span className="text-[15px] font-semibold tracking-tight text-[#111827]">
              Docflow Admin
            </span>
          </Link>
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-[#e5e9e4] bg-[#fafbf9] px-3 py-1.5 text-xs font-medium text-[#374151]">
            <ShieldIcon className="h-3.5 w-3.5 text-[#145334]" />
            <span>Control Plane</span>
          </div>
        </header>
        <main className="flex-1 flex flex-col">{children}</main>
      </div>
    );
  }

  const pageTitle = getPageTitle(pathname);
  const initials = getInitials(adminEmail);

  return (
    <div className="min-h-screen bg-[#f6f8f6] text-[#111827] flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-white border-r border-[#e5e9e4]">
        <div className="px-5 pt-5 pb-4">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#145334] text-xs font-semibold text-white">
              Df
            </span>
            <span className="text-[15px] font-semibold tracking-tight text-[#111827]">
              Docflow Admin
            </span>
          </Link>
        </div>

        <div className="px-4 pb-4">
          <div className="rounded-xl border border-[#e5e9e4] bg-[#f8faf7] px-3.5 py-3">
            <p className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6b7280]">
              Super Admin
            </p>
            <div className="mt-1.5 flex items-center gap-2">
              <ShieldIcon className="h-4 w-4 text-[#145334]" />
              <span className="text-sm font-medium text-[#111827]">Platform Control</span>
            </div>
          </div>
        </div>

        <nav className="flex-1 px-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-[#eaf4ee] text-[#145334]"
                    : "text-[#4b5563] hover:bg-[#f3f6f3] hover:text-[#111827]"
                }`}
              >
                <NavIcon href={item.href} active={active} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[#e5e9e4] p-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#eaf4ee] text-xs font-semibold text-[#145334]">
              {initials}
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-[#111827]">
                {adminEmail ?? "admin@docflow.in"}
              </p>
              <p className="truncate text-[11px] text-[#6b7280]">{adminRole}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            disabled={loggingOut}
            title="Sign out"
            aria-label="Sign out"
            className="rounded-lg p-1.5 text-[#6b7280] hover:bg-[#f3f6f3] hover:text-[#111827] disabled:opacity-50"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M6 14H3.5A1.5 1.5 0 0 1 2 12.5v-9A1.5 1.5 0 0 1 3.5 2H6M10.5 11.5L14 8l-3.5-3.5M14 8H6"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 h-14 border-b border-[#e5e9e4] bg-white px-4 lg:px-8 flex items-center justify-between">
          <div className="flex items-center gap-3">
            {/* Mobile menu trigger */}
            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-label="Toggle navigation"
              className="lg:hidden rounded-lg border border-[#e5e9e4] p-1.5 text-[#374151] hover:bg-[#f3f6f3]"
            >
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
                <path
                  d="M3 5h12M3 9h12M3 13h12"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
            </button>

            <div className="hidden sm:flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => router.back()}
                aria-label="Back"
                className="flex h-7 w-7 items-center justify-center rounded-md border border-[#e5e9e4] text-[#4b5563] hover:bg-[#f5f7f4]"
              >
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                  <path
                    d="M8.5 3.5L5 7l3.5 3.5"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
              <button
                type="button"
                onClick={() => router.forward()}
                aria-label="Forward"
                className="flex h-7 w-7 items-center justify-center rounded-md border border-[#e5e9e4] text-[#4b5563] hover:bg-[#f5f7f4]"
              >
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                  <path
                    d="M5.5 3.5L9 7l-3.5 3.5"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
            </div>

            <span className="hidden sm:block h-4 w-px bg-[#e5e9e4]" />
            <span className="text-sm font-semibold text-[#111827]">{pageTitle}</span>
          </div>

          <div className="inline-flex items-center gap-2 text-xs font-medium text-[#374151]">
            <span className="h-2 w-2 rounded-full bg-[#16a34a]" />
            <span>All systems operational</span>
          </div>
        </header>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="lg:hidden border-b border-[#e5e9e4] bg-white px-4 py-3 space-y-2">
            <nav className="space-y-1">
              {NAV_ITEMS.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium ${
                      active ? "bg-[#eaf4ee] text-[#145334]" : "text-[#4b5563]"
                    }`}
                  >
                    <NavIcon href={item.href} active={active} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
            <div className="pt-2 border-t border-[#e5e9e4] flex items-center justify-between">
              <span className="text-xs text-[#4b5563] truncate">
                {adminEmail ?? "admin@docflow.in"}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                disabled={loggingOut}
                className="text-xs font-medium text-[#b91c1c]"
              >
                {loggingOut ? "Signing out..." : "Sign out"}
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 px-4 py-6 sm:px-8 sm:py-8 pb-20 lg:pb-10">{children}</main>

        {/* Mobile Bottom Nav */}
        <nav className="lg:hidden fixed bottom-0 inset-x-0 z-20 border-t border-[#e5e9e4] bg-white grid grid-cols-5">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex flex-col items-center justify-center gap-1 py-2.5 text-[11px] font-medium ${
                  active ? "text-[#145334]" : "text-[#6b7280]"
                }`}
              >
                <NavIcon href={item.href} active={active} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </div>
  );
}
