"use client";

import { useState } from "react";
import { GitBranch, Play, Send } from "lucide-react";
import { submitDag, submitJob } from "@/lib/api";

const PAYLOAD_TEMPLATES: Record<string, string> = {
  http_request: JSON.stringify({ url: "https://", method: "GET", timeout_sec: 15 }, null, 2),
  send_webhook: JSON.stringify(
    { url: "https://", method: "POST", body: { event: "task.completed" }, timeout_sec: 10 },
    null,
    2
  ),
  generate_report: JSON.stringify(
    { report_name: "export", format: "csv", records: [{ id: 1, status: "ok" }] },
    null,
    2
  ),
  send_email: JSON.stringify(
    { to: "", subject: "", body: "" },
    null,
    2
  ),
  cpu_heavy_task: JSON.stringify({ iterations: 150000, rounds: 4 }, null, 2),
  pipeline_step: JSON.stringify({ step_name: "step_1", url: "", data: {} }, null, 2),
};

const DEFAULT_DAG_TEMPLATE = JSON.stringify(
  [
    { key: "fetch_data", job_type: "http_request", payload: { url: "https://", method: "GET" } },
    {
      key: "build_report",
      job_type: "generate_report",
      payload: { report_name: "pipeline_output", format: "csv" },
      depends_on: ["fetch_data"],
    },
  ],
  null,
  2
);

export function JobSubmitPanel({
  jobTypes,
  onSubmitted,
}: {
  jobTypes: string[];
  onSubmitted: () => void;
}) {
  const availableTypes = jobTypes.length > 0 ? jobTypes : Object.keys(PAYLOAD_TEMPLATES);
  const [mode, setMode] = useState<"single" | "dag">("single");
  const [jobType, setJobType] = useState(availableTypes[0] || "http_request");
  const [priority, setPriority] = useState(10);
  const [maxRetries, setMaxRetries] = useState(3);
  const [delaySec, setDelaySec] = useState(0);
  const [timeoutSec, setTimeoutSec] = useState("");
  const [callbackUrl, setCallbackUrl] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [payloadText, setPayloadText] = useState(PAYLOAD_TEMPLATES[availableTypes[0]] || "{}");
  const [dagText, setDagText] = useState(DEFAULT_DAG_TEMPLATE);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectJobType = (type: string) => {
    setJobType(type);
    if (PAYLOAD_TEMPLATES[type]) {
      setPayloadText(PAYLOAD_TEMPLATES[type]);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      if (mode === "dag") {
        const nodes = JSON.parse(dagText);
        if (!Array.isArray(nodes)) {
          throw new Error("DAG definition must be a JSON array of nodes");
        }
        const res = await submitDag(nodes);
        setFeedback(`Submitted DAG (${res.execution_order.join(" -> ")})`);
      } else {
        const parsedPayload = JSON.parse(payloadText || "{}");
        const job = await submitJob({
          job_type: jobType,
          payload: parsedPayload,
          priority: Number(priority),
          max_retries: Number(maxRetries),
          delay_seconds: delaySec > 0 ? Number(delaySec) : undefined,
          timeout_sec: timeoutSec.trim() ? Number(timeoutSec) : undefined,
          callback_url: callbackUrl.trim() ? callbackUrl.trim() : undefined,
          idempotency_key: idempotencyKey.trim() ? idempotencyKey.trim() : undefined,
        });
        setFeedback(
          job.deduplicated
            ? `Deduplicated existing job ${job.id} (${job.status})`
            : `Enqueued ${job.job_type} (${job.id}) -> ${job.status}`
        );
      }
      onSubmitted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-[14px] bg-white p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 pr-8">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
            <Send className="h-4 w-4" />
          </div>
          <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
            Dispatch Task or DAG Pipeline
          </h2>
        </div>
        <div className="flex rounded-full border border-[#e3e7e8] bg-[#f7f8f7] p-1 text-xs">
          <button
            type="button"
            onClick={() => setMode("single")}
            className={`rounded-full px-3.5 py-1 font-semibold transition ${
              mode === "single" ? "bg-[#111111] text-white" : "text-[#56636b] hover:text-[#20292e]"
            }`}
          >
            Single Job
          </button>
          <button
            type="button"
            onClick={() => setMode("dag")}
            className={`inline-flex items-center gap-1 rounded-full px-3.5 py-1 font-semibold transition ${
              mode === "dag" ? "bg-[#385b70] text-white" : "text-[#56636b] hover:text-[#20292e]"
            }`}
          >
            <GitBranch className="h-3 w-3" /> DAG Pipeline
          </button>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        {mode === "single" ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <label className="col-span-2 block text-xs font-medium text-[#56636b] sm:col-span-1">
                Job Type
                <select
                  value={jobType}
                  onChange={(e) => selectJobType(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                >
                  {availableTypes.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs font-medium text-[#56636b]">
                Priority (0-100)
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={priority}
                  onChange={(e) => setPriority(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
              </label>
              <label className="block text-xs font-medium text-[#56636b]">
                Max Retries
                <input
                  type="number"
                  min={0}
                  max={50}
                  value={maxRetries}
                  onChange={(e) => setMaxRetries(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
              </label>
              <label className="block text-xs font-medium text-[#56636b]">
                Delay (sec)
                <input
                  type="number"
                  min={0}
                  step={0.5}
                  value={delaySec}
                  onChange={(e) => setDelaySec(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
              </label>
              <label className="block text-xs font-medium text-[#56636b]">
                Timeout (sec, opt)
                <input
                  type="number"
                  min={1}
                  step={1}
                  placeholder="30"
                  value={timeoutSec}
                  onChange={(e) => setTimeoutSec(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="block text-xs font-medium text-[#56636b] sm:col-span-2">
                JSON Payload
                <textarea
                  rows={4}
                  value={payloadText}
                  onChange={(e) => setPayloadText(e.target.value)}
                  className="mt-1 w-full rounded-[9px] border border-[#34424a] bg-[#202b32] p-2.5 font-mono text-xs text-[#e8eef0] focus:border-[#385b70] focus:outline-none"
                />
              </label>
              <div className="flex flex-col justify-between gap-2">
                <label className="block text-xs font-medium text-[#56636b]">
                  Idempotency Key (optional)
                  <input
                    type="text"
                    placeholder="unique-request-id"
                    value={idempotencyKey}
                    onChange={(e) => setIdempotencyKey(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                  />
                </label>
                <label className="block text-xs font-medium text-[#56636b]">
                  Callback Webhook URL (opt)
                  <input
                    type="url"
                    placeholder="https://your-service/callback"
                    value={callbackUrl}
                    onChange={(e) => setCallbackUrl(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                  />
                </label>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-full border border-[#111111] bg-[#111111] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" /> {submitting ? "Dispatching..." : "Dispatch Job"}
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="space-y-2.5">
            <label className="block text-xs font-medium text-[#56636b]">
              DAG Nodes JSON Array (validated for cycles on submission)
              <textarea
                rows={7}
                value={dagText}
                onChange={(e) => setDagText(e.target.value)}
                className="mt-1 w-full rounded-[9px] border border-[#34424a] bg-[#202b32] p-3 font-mono text-xs text-[#e8eef0] focus:border-[#385b70] focus:outline-none"
              />
            </label>
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#385b70] bg-[#385b70] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#294453] disabled:opacity-50"
              >
                <GitBranch className="h-3.5 w-3.5" /> {submitting ? "Submitting DAG..." : "Submit DAG"}
              </button>
            </div>
          </div>
        )}

        {feedback && (
          <div className="rounded-lg border border-[#bddbc9] bg-[#edf6f1] px-3 py-2 text-xs text-[#265c42]">
            {feedback}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-2 text-xs text-[#991b1b]">
            {error}
          </div>
        )}
      </form>
    </div>
  );
}
