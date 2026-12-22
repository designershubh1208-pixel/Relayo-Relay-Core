"use client";

import { Activity, AlertOctagon, Cpu, Layers } from "lucide-react";
import type { MetricsSnapshot } from "@/lib/api";

export function MetricsOverview({ metrics }: { metrics: MetricsSnapshot | null }) {
  const queueDepth = metrics?.queue_depth ?? 0;
  const running = metrics?.status_counts?.RUNNING ?? 0;
  const waitingDeps = metrics?.status_counts?.WAITING_FOR_DEPS ?? 0;
  const scheduled = (metrics?.status_counts?.SCHEDULED ?? 0) + (metrics?.status_counts?.RETRYING ?? 0);
  const throughput = metrics?.throughput_per_sec ?? 0;
  const completed60s = metrics?.completed_last_60s ?? 0;
  const activeWorkers = metrics?.workers?.ACTIVE ?? 0;
  const deadWorkers = metrics?.workers?.DEAD ?? 0;
  const dlqCount = metrics?.dlq_count ?? 0;

  const cards = [
    {
      label: "Queue Depth",
      value: queueDepth.toLocaleString(),
      sub: `Redis ready: ${metrics?.redis_queue_depths?.ready ?? 0} · Delayed/Retry: ${scheduled}`,
      icon: Layers,
      accent: "text-[#385b70] border-[#dce1e3] bg-[#f5f6f5]",
    },
    {
      label: "Active Execution",
      value: running.toLocaleString(),
      sub: `Waiting on DAG deps: ${waitingDeps}`,
      icon: Activity,
      accent: "text-[#385b70] border-[#dce1e3] bg-[#f5f6f5]",
    },
    {
      label: "Throughput",
      value: `${throughput.toFixed(1)}/s`,
      sub: `${completed60s.toLocaleString()} completed in last 60s`,
      icon: Cpu,
      accent: "text-[#39805f] border-[#bddbc9] bg-[#edf6f1]",
    },
    {
      label: "Cluster & DLQ",
      value: `${activeWorkers} live`,
      sub: `Dead workers: ${deadWorkers} · DLQ: ${dlqCount}`,
      icon: AlertOctagon,
      accent:
        dlqCount > 0
          ? "text-[#991b1b] border-[#f3c2c2] bg-[#fdf0f0]"
          : "text-[#385b70] border-[#dce1e3] bg-[#f5f6f5]",
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="group relative overflow-hidden rounded-[14px] border border-[#dce1e3] bg-white p-5 transition hover:border-[#385b70]"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                {card.label}
              </span>
              <span className={`rounded-lg border p-2 ${card.accent}`}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-3 font-serif text-3xl font-medium tracking-[-0.04em] text-[#111111] tabular-nums">
              {card.value}
            </div>
            <p className="mt-1.5 text-xs text-[#56636b]">{card.sub}</p>
          </div>
        );
      })}
    </div>
  );
}
