"use client";

import type { JobStatus } from "@/lib/api";

const STATUS_STYLES: Record<JobStatus | "ACTIVE" | "DRAINING" | "DEAD", string> = {
  PENDING: "bg-[#f5f6f5] text-[#56636b] border-[#dce1e3]",
  WAITING_FOR_DEPS: "bg-[#f3f1f8] text-[#4b3f72] border-[#d8d1ea]",
  SCHEDULED: "bg-[#fdf7e7] text-[#8a5a14] border-[#ecd79f]",
  QUEUED: "bg-[#eef3f6] text-[#294453] border-[#c5d3d9]",
  RUNNING: "bg-[#e4ebee] text-[#111111] border-[#99afb9] animate-pulse",
  COMPLETED: "bg-[#edf6f1] text-[#265c42] border-[#bddbc9]",
  RETRYING: "bg-[#fef3ea] text-[#9a4b16] border-[#f0cca8]",
  DEAD_LETTER: "bg-[#fdf0f0] text-[#991b1b] border-[#f3c2c2]",
  CANCELLED: "bg-[#f5f6f5] text-[#6b7280] border-[#dce1e3] line-through",
  ACTIVE: "bg-[#edf6f1] text-[#265c42] border-[#bddbc9]",
  DRAINING: "bg-[#fdf7e7] text-[#8a5a14] border-[#ecd79f]",
  DEAD: "bg-[#fdf0f0] text-[#991b1b] border-[#f3c2c2]",
};

export function StatusBadge({ status }: { status: JobStatus | "ACTIVE" | "DRAINING" | "DEAD" }) {
  const cls = STATUS_STYLES[status] ?? "bg-[#f5f6f5] text-[#56636b] border-[#dce1e3]";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wide ${cls}`}>
      {status}
    </span>
  );
}
