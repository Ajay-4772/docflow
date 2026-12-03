"use client";

import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Home,
  LogOut,
  Menu,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AdminApiError, adminFetch } from "@/lib/api";

type AdminSession = {
  email: string;
  role: string;
};

function pageTitle(pathname: string): string {
  if (pathname.startsWith("/organizations")) return "Organizations";
  if (pathname.startsWith("/audit")) return "Audit Log";
  return "Overview";
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isLogin = pathname === "/login";

  const [session, setSession] = useState<AdminSession | null>(null);
  const [checking, setChecking] = useState(!isLogin);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
    if (isLogin) {
      setChecking(false);
      return;
    }
    let active = true;
    setChecking(true);
    adminFetch<AdminSession>("/api/v1/admin/me")
      .then((data) => {
        if (active) {
          setSession(data);
          setChecking(false);
        }
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof AdminApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [isLogin, pathname, router]);

  async function handleLogout() {
    setMobileOpen(false);
    try {
      await adminFetch("/api/v1/admin/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setSession(null);
    router.replace("/login");
  }

  if (isLogin) {
    return (
      <div className="min-h-screen bg-[#fafbfa]">
        <header className="border-b border-[var(--border)] bg-white px-6 py-3.5">
          <div className="mx-auto flex max-w-6xl items-center justify-between">
            <div className="inline-flex items-center gap-2.5">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent)] text-xs font-bold text-white">
                Df
              </span>
              <span className="text-sm font-semibold tracking-tight text-[var(--ink)]">
                Docflow Admin
              </span>
            </div>
            <span className="rounded-full bg-[var(--accent-soft)] px-3 py-1 text-[11px] font-medium text-[var(--accent)]">
              Control Plane
            </span>
          </div>
        </header>
        {children}
      </div>
    );
  }

  if (checking || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#fafbfa] text-xs text-[var(--ink-muted)]">
        Verifying Super Admin session...
      </div>
    );
  }

  const navItems = [
    { href: "/", label: "Overview", icon: Home },
    { href: "/organizations", label: "Organizations", icon: Building2 },
    { href: "/audit", label: "Audit Log", icon: ShieldAlert },
  ];

  const sidebarBody = (
    <>
      <div className="space-y-5">
        <div className="flex items-center justify-between px-1">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent)] text-xs font-bold text-white">
              Df
            </span>
            <span className="text-sm font-semibold tracking-tight text-[var(--ink)]">
              Docflow
            </span>
          </Link>
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1 text-[var(--ink-muted)] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center gap-2.5 rounded-xl border border-[var(--border)] bg-white px-3 py-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent)]">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[var(--ink)]">Super Admin</p>
            <p className="truncate text-[11px] text-[var(--ink-muted)]">Platform Control</p>
          </div>
        </div>

        <nav className="space-y-1" aria-label="Admin navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "text-[var(--ink-muted)] hover:bg-[var(--bg)] hover:text-[var(--ink)]"
                }`}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-2 border-t border-[var(--border)] pt-4">
        <div className="px-2 py-1">
          <p className="truncate text-xs font-medium text-[var(--ink)]">{session.email}</p>
          <p className="text-[11px] text-[var(--ink-muted)]">super_admin</p>
        </div>
        <button
          type="button"
          onClick={() => void handleLogout()}
          className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium text-red-600 transition-colors hover:bg-red-50"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          <span>Log out</span>
        </button>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-[#fafbfa] pb-16 md:pb-0">
      <aside className="hidden w-60 shrink-0 flex-col justify-between border-r border-[var(--border)] bg-white px-4 py-5 md:flex">
        {sidebarBody}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            onClick={() => setMobileOpen(false)}
            className="fixed inset-0 bg-black/25 backdrop-blur-[1px]"
          />
          <aside className="relative z-50 flex w-64 max-w-[80vw] flex-col justify-between border-r border-[var(--border)] bg-white px-4 py-5 shadow-xl">
            {sidebarBody}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-[var(--border)] bg-white px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Open admin menu"
              onClick={() => setMobileOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] text-[var(--ink)] md:hidden"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Go back"
                onClick={() => router.back()}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] bg-white text-[var(--ink-muted)] hover:bg-[var(--bg)] hover:text-[var(--ink)]"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                aria-label="Go forward"
                onClick={() => router.forward()}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] bg-white text-[var(--ink-muted)] hover:bg-[var(--bg)] hover:text-[var(--ink)]"
              >
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
            <h2 className="pl-1 text-sm font-semibold text-[var(--ink)]">{pageTitle(pathname)}</h2>
          </div>

          <button
            type="button"
            onClick={() => void handleLogout()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">Log out</span>
          </button>
        </header>

        <div className="flex-1">{children}</div>
      </div>

      <nav
        aria-label="Mobile admin navigation"
        className="fixed bottom-0 left-0 right-0 z-30 flex items-center justify-around border-t border-[var(--border)] bg-white/95 py-2 backdrop-blur-md md:hidden"
      >
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex flex-col items-center gap-0.5 text-[10px] font-medium ${
                active ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
