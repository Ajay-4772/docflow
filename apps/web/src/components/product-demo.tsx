"use client";

import { Play } from "lucide-react";
import { useRef, useState } from "react";

export function ProductDemo() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [playing, setPlaying] = useState(false);

  function handleStartPreview() {
    setPlaying(true);
    if (videoRef.current) {
      void videoRef.current.play();
    }
  }

  return (
    <div className="mx-auto max-w-4xl overflow-hidden rounded-2xl border border-[var(--border)] bg-white shadow-[0_24px_60px_-20px_rgba(13,38,27,0.14)]">
      <div className="flex items-center justify-between border-b border-[var(--border)] bg-[#fafbfa] px-4 py-2.5">
        <div className="flex items-center gap-1.5" aria-hidden="true">
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#e2e6e3]" />
        </div>
        <span className="rounded-md border border-[var(--border)] bg-white px-6 py-0.5 text-[11px] font-medium text-[var(--ink-muted)]">
          docflow-v1.vercel.app
        </span>
        <div className="w-10" />
      </div>

      <div className="relative bg-[#0d261b]">
        <video
          ref={videoRef}
          src="/demo.mp4"
          controls={playing}
          muted
          loop
          playsInline
          onPlay={() => setPlaying(true)}
          className="aspect-video w-full object-cover"
        />
        {!playing && (
          <div className="absolute inset-0 flex items-center justify-center bg-[#0d261b]/20 backdrop-blur-[1px]">
            <button
              type="button"
              onClick={handleStartPreview}
              className="inline-flex items-center gap-3 rounded-xl bg-[#163427] px-5 py-3 text-left text-white shadow-xl transition-transform hover:scale-[1.02]"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-[var(--accent)]">
                <Play className="ml-0.5 h-4 w-4 fill-current" aria-hidden="true" />
              </span>
              <span>
                <span className="block text-xs font-semibold">Watch product preview</span>
                <span className="block text-[11px] text-emerald-100/75">35 seconds · Live Vorzon Docs UI</span>
              </span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
