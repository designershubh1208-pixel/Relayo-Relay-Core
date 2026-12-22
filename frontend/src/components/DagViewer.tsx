"use client";

import { ArrowRight, GitBranch } from "lucide-react";
import type { Job } from "@/lib/api";
import { StatusBadge } from "./StatusBadge";

export function DagViewer({ jobs }: { jobs: Job[] }) {
  const dagJobs = jobs.filter((j) => j.depends_on.length > 0 || j.children.length > 0);
  const byId = new Map(dagJobs.map((j) => [j.id, j]));

  // Compute topological depth (stage) for each DAG job
  const depthCache = new Map<string, number>();
  const getDepth = (id: string, visiting = new Set<string>()): number => {
    if (depthCache.has(id)) return depthCache.get(id)!;
    if (visiting.has(id)) return 0;
    visiting.add(id);
    const job = byId.get(id);
    if (!job || job.depends_on.length === 0) {
      depthCache.set(id, 0);
      return 0;
    }
    const maxParent = Math.max(
      ...job.depends_on.map((pid) => (byId.has(pid) ? getDepth(pid, visiting) + 1 : 1))
    );
    depthCache.set(id, maxParent);
    return maxParent;
  };

  const columns = new Map<number, Job[]>();
  for (const job of dagJobs) {
    const d = getDepth(job.id);
    const list = columns.get(d) ?? [];
    list.push(job);
    columns.set(d, list);
  }
  const sortedStages = Array.from(columns.keys()).sort((a, b) => a - b);

  return (
    <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
            <GitBranch className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
              DAG Pipeline Viewer
            </h2>
            <p className="text-xs text-[#56636b]">{dagJobs.length} dependency-linked node(s)</p>
          </div>
        </div>
      </div>

      {dagJobs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-10 text-center text-xs text-[#56636b]">
          No active DAG pipelines. Click &ldquo;Dispatch Task&rdquo; &rarr; &ldquo;DAG Pipeline&rdquo; or submit via POST /api/v1/dags.
        </div>
      ) : (
        <div className="flex items-start gap-4 overflow-x-auto rounded-[12px] border border-[#dce1e3] bg-[#f8faf9] p-4">
          {sortedStages.map((stage, idx) => (
            <div key={stage} className="flex items-center gap-3">
              <div className="min-w-[220px] space-y-2.5">
                <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-[#385b70]">
                  Stage {stage + 1}
                </div>
                {(columns.get(stage) ?? []).map((job) => {
                  const stepName =
                    (job.payload?.step_name as string) ||
                    (job.payload?.report_name as string) ||
                    job.job_type;
                  return (
                    <div
                      key={job.id}
                      className="rounded-[9px] border border-[#b4c2c8] bg-white p-3 text-xs shadow-sm"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-semibold text-[#111111]">{stepName}</span>
                        <StatusBadge status={job.status} />
                      </div>
                      <div className="mt-2 flex items-center justify-between font-mono text-[10px] text-[#56636b]">
                        <span>{job.id.slice(0, 8)}</span>
                        <span>deps left: {job.pending_deps_count}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
              {idx < sortedStages.length - 1 && (
                <ArrowRight className="mt-6 h-4 w-4 shrink-0 text-[#688695]" />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
