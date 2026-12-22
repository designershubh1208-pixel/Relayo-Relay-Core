"use client";

import { Server } from "lucide-react";
import type { WorkerInfo } from "@/lib/api";
import { StatusBadge } from "./StatusBadge";

export function WorkerGrid({ workers }: { workers: WorkerInfo[] }) {
  const totalSlots = workers.reduce((acc, w) => acc + (w.status === "ACTIVE" ? w.concurrency : 0), 0);
  const usedSlots = workers.reduce((acc, w) => acc + (w.status === "ACTIVE" ? w.active_jobs : 0), 0);

  return (
    <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
            <Server className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
              Worker Cluster
            </h2>
            <p className="text-xs text-[#56636b]">
              {workers.length} node(s) registered · {usedSlots} / {totalSlots} active concurrency slots
            </p>
          </div>
        </div>
      </div>

      {workers.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-10 text-center text-xs text-[#56636b]">
          No worker heartbeats recorded yet. Start worker containers to begin claiming jobs.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
          {workers.map((w) => {
            const utilization =
              w.concurrency > 0 ? Math.min(100, Math.round((w.active_jobs / w.concurrency) * 100)) : 0;
            return (
              <div
                key={w.worker_id}
                className="rounded-[10px] border border-[#dce1e3] bg-[#f8faf9] p-4 transition hover:border-[#385b70]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-xs font-semibold text-[#111111]">
                    {w.worker_id}
                  </span>
                  <StatusBadge status={w.status} />
                </div>

                <div className="mt-3.5">
                  <div className="flex justify-between text-[11px] text-[#56636b]">
                    <span>Slot Utilization</span>
                    <span className="font-mono tabular-nums text-[#20292e]">
                      {w.active_jobs} / {w.concurrency} ({utilization}%)
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#dce1e3]">
                    <div
                      className="h-full rounded-full bg-[#385b70] transition-all"
                      style={{ width: `${utilization}%` }}
                    />
                  </div>
                </div>

                <div className="mt-3.5 flex items-center justify-between border-t border-[#dce1e3] pt-2.5 text-[11px] text-[#56636b]">
                  <span className="font-mono tabular-nums">
                    Done: <strong className="text-[#265c42]">{w.processed_count}</strong> · Err:{" "}
                    <strong className="text-[#991b1b]">{w.failed_count}</strong>
                  </span>
                  <span className={w.is_alive_redis ? "font-semibold text-[#39805f]" : "text-[#56636b]"}>
                    {w.is_alive_redis ? "● Lease OK" : "○ Expired"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
