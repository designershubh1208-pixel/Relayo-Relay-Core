"use client";

import { useState } from "react";
import { Download, Eye, ListFilter, Search, X, XCircle } from "lucide-react";
import { cancelJob, getApiBaseUrl, getStoredApiKey, type Job } from "@/lib/api";
import { StatusBadge } from "./StatusBadge";

const FILTER_OPTIONS = [
  "ALL",
  "QUEUED",
  "RUNNING",
  "WAITING_FOR_DEPS",
  "SCHEDULED",
  "RETRYING",
  "COMPLETED",
  "DEAD_LETTER",
  "CANCELLED",
];

const CANCELLABLE = new Set(["PENDING", "WAITING_FOR_DEPS", "SCHEDULED", "QUEUED", "RETRYING"]);

export function JobsTable({
  jobs,
  statusFilter,
  searchQuery,
  onFilterChange,
  onSearchChange,
  onChanged,
  compact = false,
  onViewAll,
}: {
  jobs: Job[];
  statusFilter: string;
  searchQuery: string;
  onFilterChange: (next: string) => void;
  onSearchChange: (next: string) => void;
  onChanged: () => void;
  compact?: boolean;
  onViewAll?: () => void;
}) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);

  const handleCancel = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await cancelJob(jobId);
      onChanged();
    } catch {
      onChanged();
    } finally {
      setBusyId(null);
    }
  };

  const visibleJobs = compact ? jobs.slice(0, 8) : jobs.slice(0, 60);

  return (
    <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
            <ListFilter className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
              {compact ? "Recent Executions" : "Jobs Ledger"}
            </h2>
            <p className="text-xs text-[#56636b]">
              {compact ? "Latest tasks processed by the cluster" : `${jobs.length} matching job record(s)`}
            </p>
          </div>
        </div>

        {compact && onViewAll ? (
          <button
            type="button"
            onClick={onViewAll}
            className="rounded-full border border-[#cbd3d6] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#20292e] transition hover:bg-[#e9edec]"
          >
            View full ledger &rarr;
          </button>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 text-[#56636b]" />
              <input
                type="text"
                placeholder="Search ID, type, key, error..."
                value={searchQuery}
                onChange={(e) => onSearchChange(e.target.value)}
                className="w-56 rounded-full border border-[#cbd3d6] bg-[#f8faf9] py-1.5 pl-8 pr-3 text-xs text-[#20292e] placeholder:text-[#56636b] focus:border-[#385b70] focus:bg-white focus:outline-none"
              />
            </div>
            <div className="flex flex-wrap gap-1 rounded-full border border-[#e3e7e8] bg-[#f7f8f7] p-1">
              {FILTER_OPTIONS.map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => onFilterChange(opt)}
                  className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                    statusFilter === opt
                      ? "bg-[#111111] text-white"
                      : "text-[#56636b] hover:bg-white hover:text-[#20292e]"
                  }`}
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {visibleJobs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-10 text-center text-xs text-[#56636b]">
          No jobs match the current filter.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#dce1e3] text-[10px] font-bold uppercase tracking-[0.12em] text-[#56636b]">
                <th className="py-2.5 pr-3">Job ID</th>
                <th className="py-2.5 pr-3">Handler</th>
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5 pr-3">Priority</th>
                <th className="py-2.5 pr-3">Attempts</th>
                <th className="py-2.5 pr-3">Worker</th>
                <th className="py-2.5 pr-3">Output / Error</th>
                <th className="py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#dce1e3]">
              {visibleJobs.map((job) => {
                const rawDownload =
                  job.result && typeof job.result.download_url === "string"
                    ? `${getApiBaseUrl()}${job.result.download_url}`
                    : null;
                const storedKey = getStoredApiKey();
                const downloadUrl =
                  rawDownload && storedKey
                    ? `${rawDownload}?api_key=${encodeURIComponent(storedKey)}`
                    : rawDownload;
                return (
                  <tr
                    key={job.id}
                    onClick={() => setSelectedJob(job)}
                    className="cursor-pointer transition hover:bg-[#f7f7f5]"
                  >
                    <td className="py-2.5 pr-3 font-mono text-[#56636b]">{job.id.slice(0, 8)}</td>
                    <td className="py-2.5 pr-3 font-semibold text-[#111111]">{job.job_type}</td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="py-2.5 pr-3 font-mono tabular-nums text-[#20292e]">{job.priority}</td>
                    <td className="py-2.5 pr-3 font-mono tabular-nums text-[#20292e]">
                      {job.attempts} / {job.max_retries + 1}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[#56636b]">{job.locked_by || "—"}</td>
                    <td className="max-w-xs truncate py-2.5 pr-3 text-[#56636b]">
                      {job.last_error ? (
                        <span className="text-[#991b1b]">{job.last_error}</span>
                      ) : job.result ? (
                        <span className="font-mono text-[11px] text-[#265c42]">
                          {JSON.stringify(job.result)}
                        </span>
                      ) : (
                        <span>{new Date(job.created_at).toLocaleTimeString()}</span>
                      )}
                    </td>
                    <td
                      className="space-x-1.5 py-2.5 text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => setSelectedJob(job)}
                        className="inline-flex items-center gap-1 rounded-md border border-[#cbd3d6] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#20292e] hover:bg-[#e9edec]"
                      >
                        <Eye className="h-3 w-3" /> Inspect
                      </button>
                      {downloadUrl && (
                        <a
                          href={downloadUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-md border border-[#bddbc9] bg-[#edf6f1] px-2.5 py-1 text-[11px] font-semibold text-[#265c42] hover:bg-[#dff0e6]"
                        >
                          <Download className="h-3 w-3" /> Report
                        </a>
                      )}
                      {CANCELLABLE.has(job.status) && (
                        <button
                          type="button"
                          onClick={() => handleCancel(job.id)}
                          disabled={busyId === job.id}
                          className="inline-flex items-center gap-1 rounded-md border border-[#cbd3d6] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#56636b] hover:border-[#f3c2c2] hover:bg-[#fdf0f0] hover:text-[#991b1b] disabled:opacity-50"
                        >
                          <XCircle className="h-3 w-3" /> Cancel
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {selectedJob && (
        <div className="fixed inset-0 z-50 flex justify-end bg-[#20292e]/40 backdrop-blur-sm">
          <div className="flex h-full w-full max-w-xl flex-col border-l border-[#dce1e3] bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#dce1e3] px-6 py-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h3 className="font-serif text-lg font-medium text-[#111111]">{selectedJob.job_type}</h3>
                  <StatusBadge status={selectedJob.status} />
                </div>
                <p className="mt-0.5 font-mono text-xs text-[#56636b]">{selectedJob.id}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedJob(null)}
                className="rounded-lg p-1.5 text-[#56636b] hover:bg-[#f5f6f5] hover:text-[#111111]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-6 text-xs">
              <div className="grid grid-cols-2 gap-3 rounded-[12px] border border-[#dce1e3] bg-[#f8faf9] p-4">
                <div>
                  <div className="text-[11px] text-[#56636b]">Priority</div>
                  <div className="mt-0.5 font-mono font-semibold text-[#111111]">{selectedJob.priority}</div>
                </div>
                <div>
                  <div className="text-[11px] text-[#56636b]">Attempts</div>
                  <div className="mt-0.5 font-mono font-semibold text-[#111111]">
                    {selectedJob.attempts} / {selectedJob.max_retries + 1}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#56636b]">Idempotency Key</div>
                  <div className="mt-0.5 truncate font-mono text-[#20292e]">
                    {selectedJob.idempotency_key || "—"}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#56636b]">Worker Lock</div>
                  <div className="mt-0.5 font-mono text-[#20292e]">
                    {selectedJob.locked_by || "—"}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#56636b]">Created</div>
                  <div className="mt-0.5 font-mono text-[#56636b]">
                    {new Date(selectedJob.created_at).toLocaleString()}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#56636b]">Completed</div>
                  <div className="mt-0.5 font-mono text-[#56636b]">
                    {selectedJob.completed_at ? new Date(selectedJob.completed_at).toLocaleString() : "—"}
                  </div>
                </div>
              </div>

              {selectedJob.last_error && (
                <div className="rounded-[10px] border border-[#f3c2c2] bg-[#fdf0f0] p-3.5 text-[#991b1b]">
                  <div className="mb-1 text-[10px] font-bold uppercase tracking-[0.12em]">
                    Last Error
                  </div>
                  <div className="font-mono">{selectedJob.last_error}</div>
                </div>
              )}

              <div>
                <div className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                  Payload
                </div>
                <pre className="overflow-x-auto rounded-[9px] border border-[#34424a] bg-[#202b32] p-3.5 font-mono text-[#e8eef0]">
                  {JSON.stringify(selectedJob.payload, null, 2)}
                </pre>
              </div>

              {selectedJob.result && (
                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                      Execution Result
                    </span>
                    {typeof selectedJob.result.download_url === "string" && (
                      <a
                        href={
                          getStoredApiKey()
                            ? `${getApiBaseUrl()}${selectedJob.result.download_url}?api_key=${encodeURIComponent(getStoredApiKey())}`
                            : `${getApiBaseUrl()}${selectedJob.result.download_url}`
                        }
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-[#bddbc9] bg-[#edf6f1] px-2.5 py-1 text-[11px] font-semibold text-[#265c42] hover:bg-[#dff0e6]"
                      >
                        <Download className="h-3 w-3" /> Download Artifact
                      </a>
                    )}
                  </div>
                  <pre className="overflow-x-auto rounded-[9px] border border-[#34424a] bg-[#202b32] p-3.5 font-mono text-[#cde7d8]">
                    {JSON.stringify(selectedJob.result, null, 2)}
                  </pre>
                </div>
              )}

              {(selectedJob.depends_on.length > 0 || selectedJob.children.length > 0) && (
                <div className="rounded-[12px] border border-[#dce1e3] bg-[#f8faf9] p-4">
                  <div className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                    DAG Lineage
                  </div>
                  <div className="space-y-1 font-mono text-[11px] text-[#56636b]">
                    <div>Parents: {selectedJob.depends_on.join(", ") || "None"}</div>
                    <div>Children: {selectedJob.children.join(", ") || "None"}</div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
