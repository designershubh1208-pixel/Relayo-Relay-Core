"use client";

import { useState } from "react";
import { RotateCcw, Skull, Trash2 } from "lucide-react";
import { deleteDlqEntry, replayDlqJob, type DeadLetterEntry } from "@/lib/api";

export function DlqTable({
  entries,
  onChanged,
}: {
  entries: DeadLetterEntry[];
  onChanged: () => void;
}) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleReplay = async (entryId: string) => {
    setBusyId(entryId);
    setError(null);
    try {
      await replayDlqJob(entryId);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (entryId: string) => {
    setBusyId(entryId);
    setError(null);
    try {
      await deleteDlqEntry(entryId);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div
            className={`rounded-lg border p-2 ${
              entries.length > 0
                ? "border-[#f3c2c2] bg-[#fdf0f0] text-[#991b1b]"
                : "border-[#dce1e3] bg-[#f5f6f5] text-[#385b70]"
            }`}
          >
            <Skull className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
              Dead-Letter Queue (DLQ)
            </h2>
            <p className="text-xs text-[#56636b]">{entries.length} failed job(s) awaiting inspection</p>
          </div>
        </div>
      </div>

      {error && (
        <div className="mb-3 rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-2 text-xs text-[#991b1b]">
          {error}
        </div>
      )}

      {entries.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-8 text-center text-xs text-[#56636b]">
          Dead-letter queue is empty. Jobs that exhaust all retry attempts appear here for inspection and replay.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#dce1e3] text-[10px] font-bold uppercase tracking-[0.12em] text-[#56636b]">
                <th className="py-2 pr-3">Job ID</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Attempts</th>
                <th className="py-2 pr-3">Replays</th>
                <th className="py-2 pr-3">Error</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#dce1e3]">
              {entries.map((entry) => (
                <tr key={entry.id} className="hover:bg-[#f7f7f5]">
                  <td className="py-2.5 pr-3 font-mono text-[#56636b]">{entry.job_id.slice(0, 8)}</td>
                  <td className="py-2.5 pr-3 font-semibold text-[#111111]">{entry.job_type}</td>
                  <td className="py-2.5 pr-3 text-[#20292e]">{entry.attempts}</td>
                  <td className="py-2.5 pr-3 text-[#20292e]">{entry.replay_count}</td>
                  <td className="max-w-xs truncate py-2.5 pr-3 text-[#991b1b]" title={entry.error_message}>
                    {entry.error_message}
                  </td>
                  <td className="space-x-1.5 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => handleReplay(entry.id)}
                      disabled={busyId === entry.id}
                      className="inline-flex items-center gap-1 rounded-md border border-[#c5d3d9] bg-[#eef3f6] px-2.5 py-1 text-[11px] font-semibold text-[#294453] hover:bg-[#e4ebee] disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" />
                      {busyId === entry.id ? "Working..." : "Replay"}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(entry.id)}
                      disabled={busyId === entry.id}
                      title="Dismiss DLQ entry"
                      className="inline-flex items-center gap-1 rounded-md border border-[#f3c2c2] bg-[#fdf0f0] px-2 py-1 text-[11px] text-[#991b1b] hover:bg-[#fae2e2] disabled:opacity-50"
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
