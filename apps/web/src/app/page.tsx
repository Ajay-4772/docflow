import { SystemHealthPanel } from "@/components/system-health-panel";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-4xl px-6 py-12">
      <header className="border-b border-gray-200 pb-6">
        <div className="flex items-center justify-between">
          <div>
            <span className="inline-block rounded border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
              Phase 1 — Foundation
            </span>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-gray-900">
              DocuFlow
            </h1>
            <p className="mt-1 text-sm text-gray-600">
              AI extracts. Deterministic code validates. Humans approve only what is uncertain.
            </p>
          </div>
        </div>
      </header>

      <section className="mt-8">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-gray-500">
          Backend &amp; Infrastructure Readiness
        </h2>
        <div className="mt-3">
          <SystemHealthPanel />
        </div>
      </section>
    </main>
  );
}
