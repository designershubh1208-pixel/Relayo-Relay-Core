"use client";

import { useState } from "react";
import { CodeBlock } from "./CodeBlock";

interface QuickstartTab {
  id: string;
  label: string;
  title: string;
  language: string;
  code: string;
}

const QUICKSTART_TABS: QuickstartTab[] = [
  {
    id: "curl",
    label: "cURL",
    title: "POST /api/v1/jobs (cURL)",
    language: "bash",
    code: `curl -X POST https://your-relayo-domain/api/v1/jobs \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: REC-XXXXXXXXXXXX" \\
  -d '{
    "job_type": "generate_report",
    "payload": {
      "report_name": "daily_summary",
      "format": "csv",
      "records": [{ "order_id": "ord_101", "total": 49.0 }]
    },
    "priority": 20,
    "idempotency_key": "daily-summary-2026-12-25"
  }'`,
  },
  {
    id: "fetch",
    label: "JavaScript (fetch)",
    title: "POST /api/v1/jobs (fetch)",
    language: "javascript",
    code: `const res = await fetch("https://your-relayo-domain/api/v1/jobs", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-API-Key": "REC-XXXXXXXXXXXX",
  },
  body: JSON.stringify({
    job_type: "generate_report",
    payload: {
      report_name: "daily_summary",
      format: "csv",
      records: [{ order_id: "ord_101", total: 49.0 }],
    },
    priority: 20,
    idempotency_key: "daily-summary-2026-12-25",
  }),
});

const job = await res.json(); // 202 Accepted (or 200 OK if deduplicated)
console.log(job.id, job.status);`,
  },
  {
    id: "python",
    label: "Python (requests)",
    title: "POST /api/v1/jobs (requests)",
    language: "python",
    code: `import requests

resp = requests.post(
    "https://your-relayo-domain/api/v1/jobs",
    headers={
        "Content-Type": "application/json",
        "X-API-Key": "REC-XXXXXXXXXXXX",
    },
    json={
        "job_type": "generate_report",
        "payload": {
            "report_name": "daily_summary",
            "format": "csv",
            "records": [{"order_id": "ord_101", "total": 49.0}],
        },
        "priority": 20,
        "idempotency_key": "daily-summary-2026-12-25",
    },
    timeout=10,
)
resp.raise_for_status()
job = resp.json()  # 202 Accepted (or 200 OK if deduplicated)
print(job["id"], job["status"])`,
  },
];

export function ApiQuickstartTabs() {
  const [active, setActive] = useState<string>(QUICKSTART_TABS[0].id);
  const current = QUICKSTART_TABS.find((t) => t.id === active) ?? QUICKSTART_TABS[0];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {QUICKSTART_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActive(tab.id)}
            className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
              active === tab.id
                ? "border-[#111111] bg-[#111111] text-white"
                : "border-[#cbd3d6] bg-white text-[#20292e] hover:bg-[#f5f6f5]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <CodeBlock code={current.code} title={current.title} language={current.language} />
    </div>
  );
}
