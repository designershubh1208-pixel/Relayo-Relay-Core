"use client";

import { useState } from "react";
import { CodeBlock } from "./CodeBlock";

const SNIPPETS: Array<{ id: string; label: string; title: string; code: string }> = [
  {
    id: "curl",
    label: "cURL",
    title: "Submit a job with idempotency & callback",
    code: `curl -X POST http://localhost:8000/api/v1/jobs \\
  -H "Content-Type: application/json" \\
  -d '{
    "job_type": "generate_report",
    "payload": {
      "report_name": "invoice_8421",
      "format": "csv",
      "records": [{ "sku": "PRO-PLAN", "qty": 1, "total": 99.0 }]
    },
    "idempotency_key": "order-8421-invoice",
    "callback_url": "https://your-app.com/webhooks/task-done",
    "priority": 20
  }'`,
  },
  {
    id: "node",
    label: "Node.js / Next.js",
    title: "app/api/checkout/route.ts",
    code: `export async function POST(req: Request) {
  const { orderId, items } = await req.json();

  const res = await fetch("http://localhost:8000/api/v1/jobs", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": process.env.TASK_ENGINE_API_KEY ?? "",
    },
    body: JSON.stringify({
      job_type: "generate_report",
      payload: { report_name: \`invoice_\${orderId}\`, format: "csv", records: items },
      idempotency_key: \`checkout-\${orderId}\`,
      callback_url: "https://my-app.com/api/webhooks/job-done",
      priority: 25,
    }),
  });

  const job = await res.json();
  return Response.json({ status: "queued", jobId: job.id });
}`,
  },
  {
    id: "python",
    label: "Python / FastAPI",
    title: "enqueue_pipeline.py",
    code: `import httpx

async def run_etl_pipeline():
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "http://localhost:8000/api/v1/dags",
            json={
                "nodes": [
                    {"key": "fetch", "job_type": "http_request", "payload": {"url": "https://api.partner.com/orders"}},
                    {"key": "score", "job_type": "cpu_heavy_task", "payload": {"iterations": 120000}, "depends_on": ["fetch"]},
                    {"key": "export", "job_type": "generate_report", "payload": {"report_name": "daily_etl"}, "depends_on": ["score"]},
                ]
            },
        )
        return resp.json()["execution_order"]`,
  },
  {
    id: "docker",
    label: "Docker Network",
    title: "Connect another Docker app via relayo_net",
    code: `# 1. Create shared network once
docker network create relayo_net

# 2. Add to your app's docker-compose.yml:
# networks:
#   default:
#     name: relayo_net
#     external: true

# Your app calls Relayo at:
http://tasksched_api:8000/api/v1/jobs

# Relayo workers call your app back at:
http://your-app-service:4000/internal/run-task`,
  },
];

export function InteractiveCodeTabs() {
  const [active, setActive] = useState("curl");
  const current = SNIPPETS.find((s) => s.id === active) ?? SNIPPETS[0];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {SNIPPETS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActive(tab.id)}
            className={`rounded-sm px-3.5 py-2 text-xs font-semibold transition ${
              active === tab.id
                ? "bg-primary-500 text-white shadow-sm"
                : "border border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-50"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <CodeBlock code={current.code} title={current.title} />
    </div>
  );
}
