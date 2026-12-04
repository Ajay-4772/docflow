"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  Bell,
  Download,
  FileText,
  Home,
  Inbox,
  LogOut,
  Menu,
  Plus,
  Search,
  Settings,
  User,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";
import { BrandLogo } from "@/components/brand-logo";
import { apiFetch } from "@/lib/api";

const PUBLIC_PATHS = new Set([
  "/",
  "/login",
  "/signup",
  "/forgot-password",
  "/reset-password",
  "/privacy",
  "/terms",
]);

type CurrentUser = {
  full_name: string;
  email: string;
  organization_name: string;
  role: string;
};

type DocumentStats = {
  by_status: Record<string, number>;
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "DF";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function pageTitle(pathname: string): string {
  if (pathname.startsWith("/dashboard")) return "Overview";
  if (pathname.startsWith("/documents/upload")) return "Upload";
  if (pathname.startsWith("/documents")) return "Documents";
  if (pathname.startsWith("/exports")) return "Exports";
  if (pathname.startsWith("/settings/usage")) return "Settings";
  if (pathname.startsWith("/settings/team")) return "Team";
  if (pathname.startsWith("/audit")) return "Audit Log";
  if (pathname.startsWith("/profile")) return "Profile";
  return "Workspace";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const isPublic = PUBLIC_PATHS.has(pathname);
  const isReviewScreen = /^\/documents\/[^/]+\/review/.test(pathname);

  const [user, setUser] = useState<CurrentUser | null>(null);
  const [reviewCount, setReviewCount] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setMobileNavOpen(false);
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (isPublic) return;
    let active = true;
    apiFetch<CurrentUser>("/api/v1/auth/me")
      .then((data) => {
        if (active) setUser(data);
      })
      .catch(() => {
        if (active) setUser(null);
      });
    apiFetch<DocumentStats>("/api/v1/documents/stats/summary")
      .then((stats) => {
        if (active) setReviewCount(stats.by_status["NEEDS_REVIEW"] ?? 0);
      })
      .catch(() => {
        if (active) setReviewCount(null);
      });
    return () => {
      active = false;
    };
  }, [isPublic, pathname]);

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  async function handleLogout() {
    setMenuOpen(false);
    setMobileNavOpen(false);
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore if already logged out
    }
    if (typeof window !== "undefined") {
      window.sessionStorage.removeItem("docflow_csrf");
    }
    setUser(null);
    router.push("/login");
  }

  function handleSearch(e: FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    router.push(q ? `/documents?search=${encodeURIComponent(q)}` : "/documents");
  }

  if (isPublic) {
    return (
      <>
        <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-white/90 backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
            <BrandLogo href="/" />

            <nav className="hidden items-center gap-7 text-xs font-medium text-[var(--ink-muted)] md:flex">
              <Link href="/#preview" className="transition-colors hover:text-[var(--ink)]">
                Product
              </Link>
              <Link href="/#how-it-works" className="transition-colors hover:text-[var(--ink)]">
                How it works
              </Link>
              <Link href="/#security" className="transition-colors hover:text-[var(--ink)]">
                Security
              </Link>
            </nav>

            <div className="flex items-center gap-2">
              <Link
                href="/login"
                className="rounded-lg px-3 py-1.5 text-xs font-medium text-[var(--ink-muted)] transition-colors hover:text-[var(--ink)]"
              >
                Log in
              </Link>
              <Link
                href="/signup"
                className="rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
              >
                Start free
              </Link>
              <button
                type="button"
                aria-label="Toggle public menu"
                onClick={() => setMobileNavOpen((prev) => !prev)}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] text-[var(--ink)] md:hidden"
              >
                {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {mobileNavOpen && (
            <div className="border-t border-[var(--border)] bg-white px-4 py-3 md:hidden">
              <nav className="flex flex-col gap-2 text-xs font-medium text-[var(--ink-muted)]">
                <Link href="/#preview" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                  Product
                </Link>
                <Link
                  href="/#how-it-works"
                  onClick={() => setMobileNavOpen(false)}
                  className="py-1.5"
                >
                  How it works
                </Link>
                <Link href="/#security" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                  Security
                </Link>
              </nav>
            </div>
          )}
        </header>
        {children}
      </>
    );
  }

  if (isReviewScreen) {
    return <div className="min-h-screen bg-[var(--bg-soft)]">{children}</div>;
  }

  const sidebarItems = [
    { href: "/dashboard", label: "Overview", icon: Home },
    { href: "/documents", label: "Documents", icon: FileText },
    {
      href: "/documents?status=NEEDS_REVIEW",
      label: "Review queue",
      icon: Inbox,
      badge: reviewCount,
    },
    { href: "/exports", label: "Exports", icon: Download },
  ];

  const navContent = (
    <>
      <div className="space-y-5">
        <div className="flex items-center justify-between px-1">
          <BrandLogo href="/dashboard" />
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="rounded-lg p-1 text-[var(--ink-muted)] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center gap-2.5 rounded-xl border border-[var(--border)] bg-white px-3 py-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)]">
            {initials(user?.organization_name ?? "Docflow")}
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[var(--ink)]">
              {user?.organization_name ?? "Workspace"}
            </p>
            <p className="truncate text-[11px] text-[var(--ink-muted)]">Organisation</p>
          </div>
        </div>

        <nav className="space-y-1" aria-label="Workspace">
          {sidebarItems.map((item) => {
            const Icon = item.icon;
            const baseHref = item.href.split("?")[0];
            const active =
              item.href === "/dashboard"
                ? pathname === "/dashboard"
                : item.label === "Documents"
                  ? pathname.startsWith("/documents")
                  : pathname.startsWith(baseHref) && item.label !== "Review queue";
            return (
              <Link
                key={item.label}
                href={item.href}
                className={`flex items-center justify-between rounded-xl px-3 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "text-[var(--ink-muted)] hover:bg-[var(--bg-soft)] hover:text-[var(--ink)]"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{item.label}</span>
                </span>
                {typeof item.badge === "number" && item.badge > 0 && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-800">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-2 border-t border-[var(--border)] pt-4">
        <Link
          href="/settings/usage"
          className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition-colors ${
            pathname.startsWith("/settings")
              ? "bg-[var(--accent-soft)] text-[var(--accent)]"
              : "text-[var(--ink-muted)] hover:bg-[var(--bg-soft)] hover:text-[var(--ink)]"
          }`}
        >
          <Settings className="h-4 w-4" aria-hidden="true" />
          <span>Settings</span>
        </Link>

        <Link
          href="/profile"
          className="flex items-center gap-2.5 rounded-xl px-2 py-2 transition-colors hover:bg-[var(--bg-soft)]"
        >
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#eef2ef] text-xs font-semibold text-[var(--ink)]">
            {initials(user?.full_name ?? "User")}
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-[var(--ink)]">
              {user?.full_name ?? "Account"}
            </p>
            <p className="truncate text-[11px] text-[var(--ink-muted)]">
              {user?.email ?? "View profile"}
            </p>
          </div>
        </Link>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-[#fafbfa] pb-16 md:pb-0">
      {/* Desktop Left Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col justify-between border-r border-[var(--border)] bg-white px-4 py-5 md:flex">
        {navContent}
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileNavOpen && (
          <div className="fixed inset-0 z-40 flex md:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileNavOpen(false)}
              className="fixed inset-0 bg-black/25 backdrop-blur-[1px]"
            />
            <motion.aside
              initial={{ x: -260 }}
              animate={{ x: 0 }}
              exit={{ x: -260 }}
              transition={{ type: "spring", stiffness: 360, damping: 34 }}
              className="relative z-50 flex w-64 max-w-[80vw] flex-col justify-between border-r border-[var(--border)] bg-white px-4 py-5 shadow-xl"
            >
              {navContent}
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-[var(--border)] bg-white px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Open workspace menu"
              onClick={() => setMobileNavOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] text-[var(--ink)] md:hidden"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>

            <div className="flex items-center gap-1" aria-label="History navigation">
              <button
                type="button"
                aria-label="Go back"
                onClick={() => router.back()}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] bg-white text-[var(--ink-muted)] transition-colors hover:bg-[var(--bg-soft)] hover:text-[var(--ink)]"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                aria-label="Go forward"
                onClick={() => router.forward()}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] bg-white text-[var(--ink-muted)] transition-colors hover:bg-[var(--bg-soft)] hover:text-[var(--ink)]"
              >
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            <h2 className="pl-1 text-sm font-semibold text-[var(--ink)]">{pageTitle(pathname)}</h2>
          </div>

          <div className="flex items-center gap-2">
            <form onSubmit={handleSearch} className="relative hidden lg:block">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
                aria-hidden="true"
              />
              <input
                type="search"
                placeholder="Search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-52 rounded-lg border border-[var(--border)] bg-[#fafbfa] py-1.5 pl-8 pr-3 text-xs text-[var(--ink)] focus:border-[var(--accent)] focus:bg-white focus:outline-none"
              />
            </form>

            <Link
              href="/audit"
              aria-label="Audit log"
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border)] bg-white text-[var(--ink-muted)] transition-colors hover:bg-[var(--bg-soft)] hover:text-[var(--ink)]"
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
            </Link>

            <Link
              href="/documents/upload"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Upload</span>
            </Link>

            <div className="relative" ref={menuRef}>
              <button
                type="button"
                aria-label="User profile menu"
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((prev) => !prev)}
                className="flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border)] bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)] transition-colors hover:bg-[#dcebe2]"
              >
                {user ? initials(user.full_name) : <User className="h-3.5 w-3.5" />}
              </button>

              <AnimatePresence>
                {menuOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 6, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 4, scale: 0.98 }}
                    transition={{ duration: 0.14 }}
                    className="surface-card absolute right-0 mt-2 w-60 overflow-hidden p-1.5 shadow-lg"
                  >
                    {user && (
                      <div className="border-b border-[var(--border)] px-3 py-2.5">
                        <p className="truncate text-xs font-semibold text-[var(--ink)]">
                          {user.full_name}
                        </p>
                        <p className="truncate text-[11px] text-[var(--ink-muted)]">{user.email}</p>
                        <p className="mt-1 truncate text-[11px] font-medium text-[var(--accent)]">
                          {user.organization_name} ({user.role})
                        </p>
                      </div>
                    )}
                    <div className="py-1">
                      <Link
                        href="/profile"
                        onClick={() => setMenuOpen(false)}
                        className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--bg-soft)]"
                      >
                        <User className="h-3.5 w-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                        <span>Profile</span>
                      </Link>
                      <Link
                        href="/settings/team"
                        onClick={() => setMenuOpen(false)}
                        className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--bg-soft)]"
                      >
                        <Settings
                          className="h-3.5 w-3.5 text-[var(--ink-muted)]"
                          aria-hidden="true"
                        />
                        <span>Team &amp; API keys</span>
                      </Link>
                      <button
                        type="button"
                        onClick={() => void handleLogout()}
                        className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-red-600 transition-colors hover:bg-red-50"
                      >
                        <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Log out</span>
                      </button>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </header>

        <div className="flex-1">{children}</div>
      </div>

      {/* Mobile Bottom Navigation Bar */}
      <nav
        aria-label="Mobile navigation"
        className="fixed bottom-0 left-0 right-0 z-30 flex items-center justify-around border-t border-[var(--border)] bg-white/95 py-2 backdrop-blur-md md:hidden"
      >
        <Link
          href="/dashboard"
          className={`flex flex-col items-center gap-0.5 text-[10px] font-medium ${
            pathname === "/dashboard" ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
          }`}
        >
          <Home className="h-4 w-4" aria-hidden="true" />
          <span>Overview</span>
        </Link>
        <Link
          href="/documents"
          className={`flex flex-col items-center gap-0.5 text-[10px] font-medium ${
            pathname.startsWith("/documents") ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
          }`}
        >
          <FileText className="h-4 w-4" aria-hidden="true" />
          <span>Documents</span>
        </Link>
        <Link
          href="/documents/upload"
          className="flex flex-col items-center gap-0.5 text-[10px] font-medium text-[var(--accent)]"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          <span>Upload</span>
        </Link>
        <Link
          href="/exports"
          className={`flex flex-col items-center gap-0.5 text-[10px] font-medium ${
            pathname.startsWith("/exports") ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
          }`}
        >
          <Download className="h-4 w-4" aria-hidden="true" />
          <span>Exports</span>
        </Link>
        <Link
          href="/profile"
          className={`flex flex-col items-center gap-0.5 text-[10px] font-medium ${
            pathname.startsWith("/profile") ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
          }`}
        >
          <User className="h-4 w-4" aria-hidden="true" />
          <span>Profile</span>
        </Link>
      </nav>
    </div>
  );
}
