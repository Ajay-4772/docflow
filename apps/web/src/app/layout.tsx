import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "DocuFlow",
  description: "GST Invoice Intelligence",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-zinc-50/60 text-zinc-950 antialiased">
        <nav className="sticky top-0 z-30 border-b border-zinc-200/80 bg-white/80 backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
            <Link
              href="/"
              className="text-sm font-semibold tracking-tight text-zinc-950 transition-opacity hover:opacity-75"
            >
              DocuFlow
            </Link>
            <div className="flex items-center gap-5 text-xs font-medium text-zinc-600">
              <Link href="/dashboard" className="transition-colors hover:text-zinc-950">
                Dashboard
              </Link>
              <Link href="/documents" className="transition-colors hover:text-zinc-950">
                Documents
              </Link>
              <Link href="/documents/upload" className="transition-colors hover:text-zinc-950">
                Upload
              </Link>
              <Link href="/settings/usage" className="transition-colors hover:text-zinc-950">
                Usage
              </Link>
              <Link href="/audit" className="transition-colors hover:text-zinc-950">
                Audit
              </Link>
              <Link href="/settings/team" className="transition-colors hover:text-zinc-950">
                Team
              </Link>
              <Link
                href="/login"
                className="rounded-lg bg-zinc-950 px-3 py-1.5 text-white transition-all duration-150 hover:bg-zinc-800 active:scale-[0.98]"
              >
                Sign in
              </Link>
            </div>
          </div>
        </nav>
        {children}
      </body>
    </html>
  );
}
