"use client";

import { useState } from "react";
import { CodeBlock } from "./CodeBlock";

interface LangTab {
  id: string;
  label: string;
  category: string;
  title: string;
  code: string;
}

const LANG_TABS: LangTab[] = [
  {
    id: "curl",
    label: "cURL",
    category: "CLI / REST",
    title: "Submit a job via cURL with your REC API key",
    code: `curl -X POST https://api.your-azure-engine.com/api/v1/jobs \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: REC-XXXXXXXXXXXX" \\
  -d '{
    "job_type": "send_webhook",
    "payload": {
      "url": "https://your-app.com/webhooks/order-paid",
      "body": { "orderId": "ord_9481", "amount": 49.00 }
    },
    "priority": 25,
    "idempotency_key": "order-paid-9481",
    "callback_url": "https://your-app.com/webhooks/relayo-done"
  }'`,
  },
  {
    id: "fetch",
    label: "JavaScript (fetch)",
    category: "Browser / Node 18+",
    title: "relayoClient.js (Built-in Fetch)",
    code: `const RELAYO_URL = process.env.RELAYO_API_URL || "https://api.your-azure-engine.com";
const RELAYO_KEY = process.env.RELAYO_API_KEY; // REC-XXXXXXXXXXXX

export async function enqueueJob(jobType, payload, opts = {}) {
  const res = await fetch(\`\${RELAYO_URL}/api/v1/jobs\`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": RELAYO_KEY,
    },
    body: JSON.stringify({
      job_type: jobType,
      payload,
      priority: opts.priority ?? 10,
      delay_seconds: opts.delaySeconds,
      idempotency_key: opts.idempotencyKey,
      callback_url: opts.callbackUrl,
    }),
  });
  if (!res.ok) throw new Error(\`Relayo error \${res.status}: \${await res.text()}\`);
  return res.json();
}`,
  },
  {
    id: "axios",
    label: "TypeScript / Axios",
    category: "Node.js / TS",
    title: "relayo.ts (Axios client)",
    code: `import axios from "axios";

const relayo = axios.create({
  baseURL: process.env.RELAYO_API_URL ?? "https://api.your-azure-engine.com",
  headers: {
    "X-API-Key": process.env.RELAYO_API_KEY!, // REC-XXXXXXXXXXXX
    "Content-Type": "application/json",
  },
  timeout: 10_000,
});

export async function dispatchReport(orderId: string) {
  const { data } = await relayo.post("/api/v1/jobs", {
    job_type: "generate_report",
    payload: { report_name: \`invoice_\${orderId}\`, format: "csv", records: [{ orderId }] },
    idempotency_key: \`invoice-\${orderId}\`,
  });
  return data; // { id, status: "QUEUED", ... }
}`,
  },
  {
    id: "nextjs",
    label: "Next.js (App Router)",
    category: "Framework",
    title: "app/api/orders/route.ts",
    code: `import { NextResponse } from "next/server";

export async function POST(req: Request) {
  const { orderId, customerEmail } = await req.json();

  const res = await fetch(\`\${process.env.RELAYO_API_URL}/api/v1/dags\`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": process.env.RELAYO_API_KEY!, // REC-XXXXXXXXXXXX
    },
    body: JSON.stringify({
      nodes: [
        {
          key: "generate_invoice",
          job_type: "generate_report",
          payload: { report_name: \`inv_\${orderId}\`, format: "csv", records: [{ orderId }] },
        },
        {
          key: "email_customer",
          job_type: "send_email",
          payload: { to: customerEmail, subject: "Order confirmed", body: "Invoice attached." },
          depends_on: ["generate_invoice"],
        },
      ],
    }),
  });

  const dag = await res.json();
  return NextResponse.json({ queued: true, executionOrder: dag.execution_order }, { status: 202 });
}`,
  },
  {
    id: "express",
    label: "Node.js / Express",
    category: "Framework",
    title: "server.js (Express route)",
    code: `import express from "express";

const app = express();
app.use(express.json());

app.post("/checkout", async (req, res) => {
  const response = await fetch(\`\${process.env.RELAYO_API_URL}/api/v1/jobs\`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": process.env.RELAYO_API_KEY, // REC-XXXXXXXXXXXX
    },
    body: JSON.stringify({
      job_type: "send_webhook",
      payload: { url: "https://erp.example.com/sync", body: req.body },
      priority: 30,
    }),
  });
  const job = await response.json();
  res.status(202).json({ jobId: job.id, status: job.status });
});`,
  },
  {
    id: "python_httpx",
    label: "Python (httpx)",
    category: "Async Python",
    title: "relayo_async.py",
    code: `import os
import httpx

RELAYO_URL = os.environ["RELAYO_API_URL"]
RELAYO_KEY = os.environ["RELAYO_API_KEY"]  # REC-XXXXXXXXXXXX

async def submit_task(job_type: str, payload: dict) -> dict:
    async with httpx.AsyncClient(base_url=RELAYO_URL, timeout=10.0) as client:
        resp = await client.post(
            "/api/v1/jobs",
            headers={"X-API-Key": RELAYO_KEY},
            json={
                "job_type": job_type,
                "payload": payload,
                "priority": 20,
                "max_retries": 3,
            },
        )
        resp.raise_for_status()
        return resp.json()`,
  },
  {
    id: "python_requests",
    label: "Python (requests)",
    category: "Sync Python / Django / Flask",
    title: "tasks_client.py",
    code: `import os
import requests

def queue_background_job(job_type: str, payload: dict, idempotency_key: str | None = None):
    resp = requests.post(
        f"{os.environ['RELAYO_API_URL']}/api/v1/jobs",
        headers={
            "X-API-Key": os.environ["RELAYO_API_KEY"],  # REC-XXXXXXXXXXXX
            "Content-Type": "application/json",
        },
        json={
            "job_type": job_type,
            "payload": payload,
            "idempotency_key": idempotency_key,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()`,
  },
  {
    id: "fastapi",
    label: "FastAPI (Python)",
    category: "Framework",
    title: "main.py (FastAPI endpoint -> Relay Core)",
    code: `import os
import httpx
from fastapi import FastAPI

app = FastAPI()
RELAYO_URL = os.environ["RELAYO_API_URL"]
RELAYO_KEY = os.environ["RELAYO_API_KEY"]  # REC-XXXXXXXXXXXX

@app.post("/exports")
async def trigger_export(account_id: str):
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{RELAYO_URL}/api/v1/jobs",
            headers={"X-API-Key": RELAYO_KEY},
            json={
                "job_type": "cpu_heavy_task",
                "payload": {"iterations": 120000, "rounds": 4, "account_id": account_id},
                "idempotency_key": f"export-{account_id}",
            },
        )
        r.raise_for_status()
        return r.json()`,
  },
  {
    id: "go",
    label: "Go (net/http)",
    category: "Go",
    title: "relayo_client.go",
    code: `package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"os"
	"time"
)

func EnqueueJob(jobType string, payload map[string]any) (*http.Response, error) {
	body, _ := json.Marshal(map[string]any{
		"job_type": jobType,
		"payload":  payload,
		"priority": 15,
	})
	req, err := http.NewRequest("POST", os.Getenv("RELAYO_API_URL")+"/api/v1/jobs", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-API-Key", os.Getenv("RELAYO_API_KEY")) // REC-XXXXXXXXXXXX

	client := &http.Client{Timeout: 10 * time.Second}
	return client.Do(req)
}`,
  },
  {
    id: "java",
    label: "Java / Spring Boot",
    category: "Java 17+",
    title: "RelayoService.java (java.net.http.HttpClient)",
    code: `import java.net.URI;
import java.net.http.*;

public class RelayoService {
    private static final HttpClient CLIENT = HttpClient.newHttpClient();

    public String enqueueJob(String jsonBody) throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(System.getenv("RELAYO_API_URL") + "/api/v1/jobs"))
            .header("Content-Type", "application/json")
            .header("X-API-Key", System.getenv("RELAYO_API_KEY")) // REC-XXXXXXXXXXXX
            .POST(HttpRequest.BodyPublishers.ofString(jsonBody))
            .build();

        HttpResponse<String> res = CLIENT.send(req, HttpResponse.BodyHandlers.ofString());
        return res.body();
    }
}`,
  },
  {
    id: "php",
    label: "PHP / Laravel",
    category: "PHP",
    title: "RelayoJobController.php (Laravel Http facade)",
    code: `<?php

use Illuminate\\Support\\Facades\\Http;

$response = Http::withHeaders([
    'X-API-Key' => env('RELAYO_API_KEY'), // REC-XXXXXXXXXXXX
])->post(env('RELAYO_API_URL') . '/api/v1/jobs', [
    'job_type' => 'http_request',
    'payload'  => [
        'url'    => 'https://api.partner.com/v1/notify',
        'method' => 'POST',
    ],
    'priority' => 20,
]);

$job = $response->json();`,
  },
  {
    id: "ruby",
    label: "Ruby / Rails",
    category: "Ruby",
    title: "relayo_client.rb (Net::HTTP)",
    code: `require "net/http"
require "json"

uri = URI("#{ENV.fetch('RELAYO_API_URL')}/api/v1/jobs")
req = Net::HTTP::Post.new(uri, {
  "Content-Type" => "application/json",
  "X-API-Key" => ENV.fetch("RELAYO_API_KEY") # REC-XXXXXXXXXXXX
})
req.body = {
  job_type: "send_webhook",
  payload: { url: "https://your-app.com/hooks", body: { ok: true } },
  priority: 10
}.to_json

res = Net::HTTP.start(uri.hostname, uri.port, use_ssl: uri.scheme == "https") { |http| http.request(req) }
puts res.body`,
  },
  {
    id: "csharp",
    label: "C# / .NET",
    category: ".NET 8",
    title: "RelayoClient.cs (HttpClient)",
    code: `using System.Net.Http.Json;

using var http = new HttpClient { BaseAddress = new Uri(Environment.GetEnvironmentVariable("RELAYO_API_URL")!) };
http.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("RELAYO_API_KEY")); // REC-XXXXXXXXXXXX

var resp = await http.PostAsJsonAsync("/api/v1/jobs", new {
    job_type = "generate_report",
    payload = new { report_name = "daily_ledger", format = "csv", records = new[] { new { id = 1 } } },
    priority = 15
});

var job = await resp.Content.ReadAsStringAsync();`,
  },
];

export function MultiLangConnectTabs() {
  const [active, setActive] = useState<string>(LANG_TABS[0].id);
  const current = LANG_TABS.find((t) => t.id === active) ?? LANG_TABS[0];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {LANG_TABS.map((tab) => (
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
      <div className="flex items-center justify-between text-[11px] font-semibold text-[#56636b]">
        <span>{current.category}</span>
        <span>Auth header: X-API-Key: REC-XXXXXXXXXXXX</span>
      </div>
      <CodeBlock code={current.code} title={current.title} />
    </div>
  );
}
