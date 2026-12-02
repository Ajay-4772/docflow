import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({ subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: "Docflow Admin — Platform Control Plane",
  description: "Isolated Super Admin console for Docflow.",
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={plusJakarta.className}>
      <body className="min-h-screen antialiased">
        <header className="sticky top-0 z-20 border-b border-[var(--border)] bg-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
            <Link href="/" className="inline-flex items-center gap-2.5">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent)] text-xs font-bold text-white">
                Df
              </span>
              <span className="text-sm font-semibold text-[var(--ink)]">Docflow Admin</span>
            </Link>
            <nav className="flex items-center gap-5 text-xs font-medium text-[var(--ink-muted)]">
              <Link href="/" className="hover:text-[var(--ink)]">
                Overview
              </Link>
              <Link href="/organizations" className="hover:text-[var(--ink)]">
                Organizations
              </Link>
              <Link href="/audit" className="hover:text-[var(--ink)]">
                Audit Log
              </Link>
              <Link
                href="/login"
                className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-white hover:bg-[var(--accent-hover)]"
              >
                Admin Login
              </Link>
            </nav>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
