"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Check, FileCode2, Film, Layers, Pause, Play, ShieldCheck, Upload } from "lucide-react";
import { useEffect, useState } from "react";

const DEMO_STEPS = [
  {
    id: 0,
    title: "1. Upload invoice",
    caption: "Magic-byte & malware scan before storage",
    icon: Upload,
  },
  {
    id: 1,
    title: "2. Extract & GST validate",
    caption: "Hybrid OCR + deterministic Decimal tax checks",
    icon: ShieldCheck,
  },
  {
    id: 2,
    title: "3. Export to Tally",
    caption: "Audit-logged JSON, CSV, and Tally Prime XML",
    icon: FileCode2,
  },
] as const;

export function ProductDemo() {
  const [view, setView] = useState<"video" | "interactive">("video");
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(true);

  useEffect(() => {
    if (view !== "interactive" || !playing) return;
    const timer = window.setInterval(() => {
      setStep((prev) => (prev + 1) % DEMO_STEPS.length);
    }, 3200);
    return () => window.clearInterval(timer);
  }, [view, playing]);

  return (
    <section aria-label="Product demo" className="surface-card overflow-hidden shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--surface-muted)]/60 px-5 py-3">
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-[var(--border)] bg-[var(--surface)] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setView("video")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                view === "video"
                  ? "bg-[var(--accent)] text-white"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              <Film className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Walkthrough video</span>
            </button>
            <button
              type="button"
              onClick={() => setView("interactive")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                view === "interactive"
                  ? "bg-[var(--accent)] text-white"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Interactive</span>
            </button>
          </div>
          {view === "interactive" && (
            <button
              type="button"
              onClick={() => setPlaying((p) => !p)}
              aria-label={playing ? "Pause demo" : "Play demo"}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-[var(--surface-muted)]"
            >
              {playing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              <span>{playing ? "Pause" : "Play"}</span>
            </button>
          )}
        </div>

        {view === "interactive" && (
          <div className="flex items-center gap-1.5">
            {DEMO_STEPS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setStep(item.id);
                }}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  step === item.id
                    ? "bg-[var(--accent)] text-white"
                    : "text-[var(--ink-muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)]"
                }`}
              >
                {item.title}
              </button>
            ))}
          </div>
        )}
      </div>

      {view === "video" ? (
        <div className="bg-[#0f172a]">
          <video
            src="/demo.mp4"
            controls
            autoPlay
            muted
            loop
            playsInline
            className="aspect-video w-full object-cover"
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 p-6 md:grid-cols-12 md:items-center">
          <div className="space-y-3 md:col-span-5">
            {DEMO_STEPS.map((item) => {
              const Icon = item.icon;
              const active = step === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setPlaying(false);
                    setStep(item.id);
                  }}
                  className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition-colors ${
                    active
                      ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                      : "border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-muted)]/40"
                  }`}
                >
                  <Icon
                    className={`mt-0.5 h-4 w-4 shrink-0 ${
                      active ? "text-[var(--accent)]" : "text-[var(--ink-muted)]"
                    }`}
                    aria-hidden="true"
                  />
                  <div>
                    <p className="text-xs font-semibold text-[var(--ink)]">{item.title}</p>
                    <p className="mt-0.5 text-xs text-[var(--ink-muted)]">{item.caption}</p>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="md:col-span-7">
            <AnimatePresence mode="wait">
              {step === 0 && (
                <motion.div
                  key="step-0"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.22 }}
                  className="rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface-muted)]/35 p-6"
                >
                  <p className="font-mono text-xs text-[var(--ink-muted)]">
                    POST /api/v1/documents/presign &rarr; R2 Direct PUT
                  </p>
                  <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono font-medium text-[var(--ink)]">
                        SHIV_SHANKAR_GST_INVOICE.jpg
                      </span>
                      <span className="rounded bg-[var(--accent-soft)] px-2 py-0.5 font-medium text-[#115e59]">
                        CLEAN
                      </span>
                    </div>
                    <p className="mt-2 font-mono text-xs text-[var(--ink-muted)]">
                      SHA-256 verified &middot; Magic bytes matched &middot; Retention 365d
                    </p>
                  </div>
                </motion.div>
              )}

              {step === 1 && (
                <motion.div
                  key="step-1"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.22 }}
                  className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 text-xs"
                >
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-lg bg-[var(--surface-muted)]/55 p-3">
                      <p className="text-[var(--ink-muted)]">Vendor GSTIN</p>
                      <p className="mt-1 font-mono font-medium text-[var(--ink)]">
                        19AAPCS8731C1Z9
                      </p>
                    </div>
                    <div className="rounded-lg bg-[var(--surface-muted)]/55 p-3">
                      <p className="text-[var(--ink-muted)]">Invoice total</p>
                      <p className="mt-1 font-mono font-semibold text-[var(--ink)]">
                        INR 42,480.00
                      </p>
                    </div>
                  </div>
                  <div className="mt-3 flex items-center justify-between rounded-lg bg-[var(--accent-soft)] px-3.5 py-2.5 text-[#115e59]">
                    <span className="font-medium">GSTIN Mod-36 checksum &amp; tax math</span>
                    <span className="inline-flex items-center gap-1 font-medium">
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      Passed
                    </span>
                  </div>
                </motion.div>
              )}

              {step === 2 && (
                <motion.div
                  key="step-2"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.22 }}
                  className="overflow-hidden rounded-xl border border-[var(--border)] bg-[#0f172a] p-5"
                >
                  <pre className="overflow-x-auto font-mono text-[11px] leading-relaxed text-slate-200">
                    {`<VOUCHER VCHTYPE="Purchase" ACTION="Create">
  <DATE>20261118</DATE>
  <PARTYGSTIN>19AAPCS8731C1Z9</PARTYGSTIN>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Purchase Account</LEDGERNAME>
    <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
    <AMOUNT>-36000.00</AMOUNT>
  </ALLLEDGERENTRIES.LIST>
</VOUCHER>`}
                  </pre>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      )}
    </section>
  );
}
