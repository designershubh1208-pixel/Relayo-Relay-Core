"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface TelemetryPoint {
  time: string;
  throughput: number;
  queued: number;
  running: number;
}

export function ThroughputChart({ history }: { history: TelemetryPoint[] }) {
  return (
    <div className="rounded-[14px] border border-[#cdd7da] bg-white p-5 shadow-[0_14px_40px_rgba(39,57,66,0.04)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
            Real-Time Relay Core Telemetry
          </h2>
          <p className="text-xs text-[#56636b]">
            Live completions/sec, queued backlog, and concurrent worker execution
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs font-medium text-[#56636b]">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#39805f]" /> Throughput/s
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#385b70]" /> Queued
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#688695]" /> Running
          </span>
        </div>
      </div>

      <div className="h-64 w-full rounded-[10px] border border-[#dce1e3] bg-[#f8faf9] p-2">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={history} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
            <defs>
              <linearGradient id="gradThroughput" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#39805f" stopOpacity={0.28} />
                <stop offset="95%" stopColor="#39805f" stopOpacity={0} />
              </linearGradient>
              <linearGradient id="gradQueued" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#385b70" stopOpacity={0.22} />
                <stop offset="95%" stopColor="#385b70" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#dce1e3" vertical={false} />
            <XAxis dataKey="time" stroke="#56636b" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
            <YAxis stroke="#56636b" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
            <Tooltip
              contentStyle={{
                backgroundColor: "#ffffff",
                borderColor: "#cbd3d6",
                borderRadius: "10px",
                fontSize: "12px",
                color: "#20292e",
                boxShadow: "0 10px 25px -5px rgba(32, 41, 46, 0.12)",
              }}
            />
            <Area
              type="monotone"
              dataKey="throughput"
              name="Throughput/s"
              stroke="#39805f"
              strokeWidth={2}
              fill="url(#gradThroughput)"
              isAnimationActive={false}
            />
            <Area
              type="monotone"
              dataKey="queued"
              name="Queued"
              stroke="#385b70"
              strokeWidth={2}
              fill="url(#gradQueued)"
              isAnimationActive={false}
            />
            <Area
              type="monotone"
              dataKey="running"
              name="Running"
              stroke="#688695"
              strokeWidth={2}
              fillOpacity={0}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
