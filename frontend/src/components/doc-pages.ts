export const DOC_PAGES = [
  {
    id: "introduction",
    title: "Introduction",
    group: "Get started",
    description:
      "Understand what Relayo and the Relay Core engine are, why teams use them, and how background tasks move from your app to completion.",
    keywords: "overview what is relayo relay core architecture queue background jobs",
  },
  {
    id: "quickstart",
    title: "Quickstart",
    group: "Get started",
    description:
      "Get a REC-XXXXXXXXXXXX API key in under two minutes or run the full Relay Core stack locally with Docker Compose.",
    keywords: "register otp quickstart docker compose setup install start",
  },
  {
    id: "authentication",
    title: "Authentication & API keys",
    group: "Get started",
    description:
      "How password registration, REC-XXXXXXXXXXXX key generation, HMAC-SHA256 hashing, revocation, and rate limits work with zero external SMTP.",
    keywords: "auth api key rec password login hmac hash revoke rate limit x-api-key",
  },
  {
    id: "connect-apps",
    title: "Connect your application",
    group: "Guides",
    description:
      "Ready-to-use client examples for every major language, framework, and HTTP library plus HMAC webhook signature verification.",
    keywords: "integration sdk javascript typescript nextjs express python fastapi go java php ruby csharp curl",
  },
  {
    id: "workflows-dags",
    title: "DAG pipelines & schedules",
    group: "Guides",
    description:
      "Build multi-stage dependency workflows with shared parent results, delayed execution, idempotency keys, and recurring cron jobs.",
    keywords: "dag workflow pipeline depends_on cron schedule delay idempotency",
  },
  {
    id: "handlers",
    title: "Built-in handlers",
    group: "Guides",
    description:
      "Complete payload schemas, options, and return payloads for every built-in worker handler in Relay Core.",
    keywords: "jobs tasks http_request send_webhook send_email generate_report cpu_heavy_task pipeline_step",
  },
  {
    id: "api-reference",
    title: "API & SSE reference",
    group: "Reference",
    description:
      "Quickstart snippets, auth & security notes, full REST endpoints, Server-Sent Events stream format, Prometheus metrics, and error codes.",
    keywords: "rest endpoints sse stream events errors 400 401 404 409 429 prometheus quickstart auth security curl fetch python idempotency",
  },
  {
    id: "state-machine",
    title: "Job lifecycle & reliability",
    group: "Reference",
    description:
      "Job state transitions, FOR UPDATE SKIP LOCKED claiming, lease heartbeats, exponential backoff with jitter, and DLQ replay.",
    keywords: "state machine retry backoff dlq dead letter lease heartbeat",
  },
  {
    id: "deployment",
    title: "Vercel + Azure deployment",
    group: "Reference",
    description:
      "Production checklist for hosting the Relayo website on Vercel and running the Relay Core Docker engine 24/7 on Azure.",
    keywords: "vercel azure deploy production env cors smtp ssrf",
  },
  {
    id: "benchmarks",
    title: "Scaling & benchmarks",
    group: "Reference",
    description:
      "Per-tenant 3-worker isolation, horizontal scaling, and measured local throughput and latency benchmarks.",
    keywords: "performance throughput latency workers scaling tenant isolation",
  },
] as const;

export function pageForHash(hash: string) {
  const target = hash.replace(/^#/, "");
  return DOC_PAGES.find((page) => target === page.id || target.startsWith(page.id + "--")) ?? DOC_PAGES[0];
}
