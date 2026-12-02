import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-[calc(100vh-57px)] max-w-4xl flex-col items-center justify-center px-6 py-20 text-center">
      <div className="animate-enter space-y-6">
        <h1 className="text-4xl font-semibold tracking-tight text-zinc-950 sm:text-5xl">
          DocuFlow
        </h1>
        <p className="text-sm font-medium tracking-wide text-zinc-500">
          GST Invoice Extraction &middot; Validation &middot; Tally Export
        </p>

        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <Link
            href="/dashboard"
            className="rounded-lg bg-zinc-950 px-5 py-2.5 text-xs font-medium text-white transition-all duration-150 hover:bg-zinc-800 active:scale-[0.98]"
          >
            Dashboard
          </Link>
          <Link
            href="/documents/upload"
            className="rounded-lg border border-zinc-200 bg-white px-5 py-2.5 text-xs font-medium text-zinc-900 transition-all duration-150 hover:border-zinc-300 hover:bg-zinc-50 active:scale-[0.98]"
          >
            Upload Invoice
          </Link>
        </div>
      </div>

      <div className="animate-enter-delay mt-16 grid w-full max-w-2xl grid-cols-3 gap-4">
        <div className="card-minimal p-5">
          <p className="text-xs font-semibold text-zinc-900">Extract</p>
        </div>
        <div className="card-minimal p-5">
          <p className="text-xs font-semibold text-zinc-900">Validate</p>
        </div>
        <div className="card-minimal p-5">
          <p className="text-xs font-semibold text-zinc-900">Export</p>
        </div>
      </div>
    </main>
  );
}
