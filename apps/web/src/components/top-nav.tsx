"use client";

import { AnimatePresence, motion } from "framer-motion";
import { FileSpreadsheet, LogOut, User } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";

const WORKSPACE_NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/documents", label: "Documents" },
  { href: "/settings/usage", label: "Usage" },
  { href: "/audit", label: "Audit" },
  { href: "/settings/team", label: "Team" },
];

const PUBLIC_PATHS = new Set(["/", "/login", "/signup"]);

type CurrentUser = {
  full_name: string;
  email: string;
  organization_name: string;
  role: string;
};

export function TopNav() {
  const pathname = usePathname();
  const router = useRouter();
  const isPublic = PUBLIC_PATHS.has(pathname);

  const [user, setUser] = useState<CurrentUser | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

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

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--bg)]/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3">
        <Link
          href={isPublic ? "/" : "/dashboard"}
          className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[var(--ink)]"
        >
          <FileSpreadsheet className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
          <span>DocuFlow</span>
        </Link>

        {isPublic ? (
          <div className="flex items-center gap-2.5">
            <Link
              href="/login"
              className="rounded-lg px-3.5 py-1.5 text-xs font-medium text-[var(--ink-muted)] transition-colors hover:text-[var(--ink)]"
            >
              Log in
            </Link>
            <Link
              href="/signup"
              className="rounded-lg bg-[var(--accent)] px-4 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
            >
              Get started
            </Link>
          </div>
        ) : (
          <>
            <nav className="hidden items-center gap-1 md:flex" aria-label="Workspace">
              {WORKSPACE_NAV.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`relative rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "text-[var(--ink)]"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="nav-active-pill"
                        transition={{ type: "spring", stiffness: 380, damping: 30 }}
                        className="absolute inset-0 -z-10 rounded-lg border border-[var(--border)] bg-[var(--surface)] shadow-sm"
                      />
                    )}
                    {item.label}
                  </Link>
                );
              })}
            </nav>

            <div className="relative" ref={menuRef}>
              <button
                type="button"
                aria-label="User profile menu"
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((prev) => !prev)}
                className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] p-1.5 pr-3 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)]"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--accent-soft)] text-[var(--accent)]">
                  <User className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <span className="hidden sm:inline">{user?.full_name ?? "Account"}</span>
              </button>

              <AnimatePresence>
                {menuOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 6, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 4, scale: 0.98 }}
                    transition={{ duration: 0.15 }}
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
                        className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)]"
                      >
                        <User className="h-3.5 w-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                        <span>Profile</span>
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
          </>
        )}
      </div>
    </header>
  );
}
