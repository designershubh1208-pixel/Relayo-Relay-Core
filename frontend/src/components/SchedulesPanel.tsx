"use client";

import { useState } from "react";
import { CalendarClock, Pause, Play, Plus, Trash2 } from "lucide-react";
import {
  createSchedule,
  deleteSchedule,
  toggleSchedule,
  type ScheduleItem,
} from "@/lib/api";

export function SchedulesPanel({
  schedules,
  onChanged,
}: {
  schedules: ScheduleItem[];
  onChanged: () => void;
}) {
  const [name, setName] = useState("");
  const [mode, setMode] = useState<"interval" | "cron">("interval");
  const [intervalSec, setIntervalSec] = useState(60);
  const [cronExpr, setCronExpr] = useState("*/5 * * * *");
  const [jobType, setJobType] = useState("generate_report");
  const [payloadText, setPayloadText] = useState('{"report_name":"scheduled_digest","rows":100,"format":"csv"}');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const parsed = JSON.parse(payloadText || "{}");
      await createSchedule({
        name: name.trim(),
        cron_expr: mode === "cron" ? cronExpr.trim() : undefined,
        interval_seconds: mode === "interval" ? Number(intervalSec) : undefined,
        job_type: jobType,
        payload: parsed,
        priority: 10,
      });
      setName("");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create schedule");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
            <CalendarClock className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
              Recurring Cron &amp; Interval Schedules
            </h2>
            <p className="text-xs text-[#56636b]">{schedules.length} schedule(s) configured</p>
          </div>
        </div>
      </div>

      <form onSubmit={handleCreate} className="mb-4 grid grid-cols-1 gap-2.5 sm:grid-cols-6">
        <input
          type="text"
          required
          placeholder="Schedule name (e.g. hourly-sync)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
        />
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as "interval" | "cron")}
          className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
        >
          <option value="interval">Every N seconds</option>
          <option value="cron">Cron expression</option>
        </select>
        {mode === "interval" ? (
          <input
            type="number"
            min={5}
            value={intervalSec}
            onChange={(e) => setIntervalSec(Number(e.target.value))}
            className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
          />
        ) : (
          <input
            type="text"
            value={cronExpr}
            onChange={(e) => setCronExpr(e.target.value)}
            placeholder="*/5 * * * *"
            className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 font-mono text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
          />
        )}
        <select
          value={jobType}
          onChange={(e) => setJobType(e.target.value)}
          className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
        >
          <option value="generate_report">generate_report</option>
          <option value="http_request">http_request</option>
          <option value="send_webhook">send_webhook</option>
          <option value="send_email">send_email</option>
          <option value="cpu_heavy_task">cpu_heavy_task</option>
        </select>
        <input
          type="text"
          value={payloadText}
          onChange={(e) => setPayloadText(e.target.value)}
          placeholder='{"report_name":"digest"}'
          className="rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 font-mono text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy}
          className="inline-flex items-center justify-center gap-1 rounded-lg border border-[#111111] bg-[#111111] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" /> Add Schedule
        </button>
      </form>

      {error && (
        <div className="mb-3 rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-2 text-xs text-[#991b1b]">
          {error}
        </div>
      )}

      {schedules.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-6 text-center text-xs text-[#56636b]">
          No recurring schedules yet. Add a cron expression or interval schedule above.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#dce1e3] text-[10px] font-bold uppercase tracking-[0.12em] text-[#56636b]">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Cadence</th>
                <th className="py-2 pr-3">Job Type</th>
                <th className="py-2 pr-3">Next Run</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#dce1e3]">
              {schedules.map((s) => (
                <tr key={s.id} className="hover:bg-[#f7f7f5]">
                  <td className="py-2.5 pr-3 font-semibold text-[#111111]">{s.name}</td>
                  <td className="py-2.5 pr-3 font-mono text-[#20292e]">
                    {s.cron_expr ? `cron: ${s.cron_expr}` : `every ${s.interval_seconds}s`}
                  </td>
                  <td className="py-2.5 pr-3 text-[#20292e]">{s.job_type}</td>
                  <td className="py-2.5 pr-3 text-[#56636b]">
                    {new Date(s.next_run_at).toLocaleTimeString()}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${
                        s.enabled
                          ? "border-[#bddbc9] bg-[#edf6f1] text-[#265c42]"
                          : "border-[#dce1e3] bg-[#f5f6f5] text-[#56636b]"
                      }`}
                    >
                      {s.enabled ? "ACTIVE" : "PAUSED"}
                    </span>
                  </td>
                  <td className="space-x-1.5 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => toggleSchedule(s.id).then(onChanged)}
                      className="inline-flex items-center gap-1 rounded-md border border-[#cbd3d6] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#20292e] hover:bg-[#e9edec]"
                    >
                      {s.enabled ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                      {s.enabled ? "Pause" : "Resume"}
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteSchedule(s.id).then(onChanged)}
                      className="inline-flex items-center gap-1 rounded-md border border-[#f3c2c2] bg-[#fdf0f0] px-2 py-1 text-[11px] text-[#991b1b] hover:bg-[#fae2e2]"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
