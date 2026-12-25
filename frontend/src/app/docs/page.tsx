import Link from "next/link";
import { ArrowRight, CheckCircle2, Layers3, Lock, ShieldCheck, Terminal, Workflow, Zap } from "lucide-react";
import { ApiQuickstartTabs } from "@/components/ApiQuickstartTabs";
import { DocsWorkspace } from "@/components/DocsWorkspace";
import "../portal.css";
import "./docs.css";
import { CodeBlock } from "@/components/CodeBlock";
import { Footer } from "@/components/Footer";
import { MultiLangConnectTabs } from "@/components/MultiLangConnectTabs";
import { Navbar } from "@/components/Navbar";

const CONSOLE_URL = process.env.NEXT_PUBLIC_CONSOLE_URL || "/dashboard";

export default function DocsPage() {
  return (
    <div className="min-h-screen bg-white text-neutral-950">
      <Navbar active="docs" />

      <DocsWorkspace>
        {/* 1. INTRODUCTION */}
        <section id="introduction" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            <strong>Relayo</strong> is a distributed background job scheduler, DAG workflow
            orchestrator, and live observability platform powered by the{" "}
            <strong>Relay Core</strong> engine. Instead of making your users wait for slow tasks
            inside an HTTP request—like generating CSV/JSON reports, sending emails, delivering
            webhooks, calling third-party APIs, or running multi-step pipelines—your application
            hands the task to Relay Core over HTTP and responds immediately.
          </p>

          <h2 id="introduction--why" data-toc="What problems it solves" className="doc-subtitle">
            What problems Relayo solves
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {[
              {
                icon: Zap,
                title: "Fast API responses",
                desc: "Offload heavy or slow operations out of your web request path. POST /api/v1/jobs returns 202 Accepted in milliseconds.",
              },
              {
                icon: ShieldCheck,
                title: "Zero lost or duplicate work",
                desc: "Jobs are persisted in PostgreSQL 16 and claimed atomically via FOR UPDATE SKIP LOCKED—two workers never run the same job twice.",
              },
              {
                icon: Workflow,
                title: "Automatic crash recovery",
                desc: "Workers renew leases every 5s. If a worker crashes, the lease reaper re-queues the job automatically; exhausted jobs land in the DLQ for replay.",
              },
            ].map(({ icon: Icon, title, desc }) => (
              <div key={title} className="rounded-xl border border-neutral-200 bg-[#f8faf9] p-4">
                <span className="inline-flex rounded-lg border border-neutral-200 bg-white p-2 text-primary-500">
                  <Icon className="h-4 w-4" />
                </span>
                <div className="mt-3 text-sm font-bold text-neutral-950">{title}</div>
                <p className="mt-1 text-xs leading-relaxed text-neutral-600">{desc}</p>
              </div>
            ))}
          </div>

          <h2 id="introduction--how-it-works" data-toc="How to use Relayo" className="doc-subtitle">
            How it works (4-step workflow)
          </h2>
          <div className="space-y-3 rounded-xl border border-neutral-200 bg-white p-5">
            {[
              [
                "01",
                "Register & verify your email",
                "Go to the Register page, enter your name and email to receive a 6-digit OTP. After verifying the OTP, Relay Core emails your unique REC-XXXXXXXXXXXX API key.",
              ],
              [
                "02",
                "Connect your Control Plane & start 3 workers",
                "Verify the OTP, paste your REC-... key into the Control Plane popup, and press Enter. Relay Core immediately activates your isolated queue and 3 dedicated virtual worker slots.",
              ],
              [
                "03",
                "Send jobs from your application",
                "Include X-API-Key: REC-XXXXXXXXXXXX when calling POST /api/v1/jobs, /api/v1/dags, or /api/v1/schedules from Next.js, Python, Go, Java, PHP, Ruby, or C#.",
              ],
              [
                "04",
                "Monitor live telemetry & replay failures",
                "Watch real-time state changes over SSE in the Control Plane, download generated CSV/JSON reports, or replay Dead-Letter Queue items with one click.",
              ],
            ].map(([num, title, text]) => (
              <div key={num} className="flex items-start gap-3.5 border-b border-neutral-100 pb-3 last:border-b-0 last:pb-0">
                <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-neutral-300 bg-[#f8faf9] font-mono text-xs font-bold text-primary-500">
                  {num}
                </span>
                <div>
                  <div className="text-sm font-bold text-neutral-950">{title}</div>
                  <p className="mt-0.5 text-xs leading-relaxed text-neutral-600">{text}</p>
                </div>
              </div>
            ))}
          </div>

          <h2 id="introduction--architecture" data-toc="Architecture overview" className="doc-subtitle">
            Architecture overview
          </h2>
          <div className="overflow-x-auto rounded-xl border border-neutral-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600">
                <tr className="border-b border-neutral-200">
                  <th className="px-4 py-3">Component</th>
                  <th className="px-4 py-3">Technology</th>
                  <th className="px-4 py-3">Responsibility</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-200 bg-white text-neutral-700">
                {[
                  ["API Gateway", "FastAPI + Uvicorn", "Validates REC-... API keys, enforces rate limits & SSRF guards, persists jobs, and streams SSE telemetry."],
                  ["Durable Store", "PostgreSQL 16", "Stores users, hashed API keys, jobs, DAG edges, schedules, DLQ records, and atomic FOR UPDATE SKIP LOCKED claims."],
                  ["Queue & Cache", "Redis 7", "Manages per-user priority ZSETs, delayed schedules, 60s API key cache, rate limits, heartbeats, and Pub/Sub."],
                  ["Scheduler & Reaper", "Python Async Loop", "Promotes due delayed/retry jobs, fires cron & interval schedules, and reclaims expired worker leases."],
                  ["Worker Pool", "Concurrent Async Workers", "Executes handlers with per-job timeouts, 5s lease heartbeats, and 3 isolated concurrency slots per tenant."],
                  ["Web & Console", "Next.js + Tailwind + Recharts", "Public Portal/Docs (Vercel) and live Control Plane dashboard for jobs, DAGs, schedules, DLQ, and API keys."],
                ].map(([comp, tech, resp]) => (
                  <tr key={comp}>
                    <td className="px-4 py-2.5 font-semibold text-neutral-950">{comp}</td>
                    <td className="px-4 py-2.5 font-mono text-primary-600">{tech}</td>
                    <td className="px-4 py-2.5">{resp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-full bg-[#111111] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#38505d]"
            >
              Get your REC API Key <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              href={CONSOLE_URL}
              className="inline-flex items-center gap-2 rounded-full border border-neutral-300 bg-white px-5 py-2.5 text-xs font-semibold text-neutral-900 hover:bg-neutral-100"
            >
              Open Control Plane
            </Link>
          </div>
        </section>

        {/* 2. QUICKSTART */}
        <section id="quickstart" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            You can either start using the hosted Relay Core API right away with an email OTP, or
            run the entire 9-container stack locally with Docker Compose.
          </p>

          <h2 id="quickstart--cloud" data-toc="Option A: Hosted API" className="doc-subtitle">
            Option A · Start with a hosted REC API key
          </h2>
          <div className="rounded-xl border border-neutral-200 bg-[#f8faf9] p-5 text-xs leading-relaxed text-neutral-700">
            <ol className="list-decimal space-y-2 pl-4">
              <li>
                Open the <Link href="/register" className="font-semibold text-primary-600 hover:underline">Register page</Link> and enter your name and email address to receive your <strong>6-digit OTP</strong>.
              </li>
              <li>
                Verify the OTP—Relay Core then emails your unique{" "}
                <code className="font-mono font-semibold text-primary-600">REC-XXXXXXXXXXXX</code> API key to your verified address (locally inspect both emails at <code className="font-mono">http://localhost:8025</code>).
              </li>
              <li>
                Verify the OTP, paste your{" "}
                <code className="font-mono font-semibold text-primary-600">REC-...</code> key into the Control Plane popup, and press{" "}
                <strong>Enter</strong> to start your 3 isolated workers.
              </li>
              <li>Submit your first background job using cURL or any language SDK:</li>
            </ol>
          </div>

          <div id="quickstart--example-first-job" data-toc="Submit first job" className="doc-example">
            <CodeBlock
              title="Submit your first job"
              code={`curl -X POST https://your-relayo-domain/api/v1/jobs \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: REC-XXXXXXXXXXXX" \\
  -d '{
    "job_type": "generate_report",
    "payload": {
      "report_name": "welcome_export",
      "format": "csv",
      "records": [{ "customer": "acme", "plan": "pro", "mrr": 99 }]
    },
    "priority": 20
  }'`}
            />
          </div>

          <h2 id="quickstart--docker" data-toc="Option B: Self-host Docker" className="doc-subtitle">
            Option B · Run locally with Docker Compose
          </h2>
          <div id="quickstart--example-1" data-toc="Terminal" className="doc-example">
            <CodeBlock
              title="Terminal"
              code={`cp .env.example .env
docker compose up -d --build

# Verify Postgres, Redis, and Relay Core capabilities
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/capabilities`}
            />
          </div>

          <h2 id="quickstart--details" data-toc="Environment variables" className="doc-subtitle">
            Key environment variables (.env)
          </h2>
          <div className="rounded-xl border border-neutral-200 bg-neutral-50 p-4">
            <div className="flex items-center gap-2 text-xs font-bold text-neutral-900">
              <Terminal className="h-4 w-4 text-primary-500" /> Configuration Reference
            </div>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-neutral-200 text-neutral-600">
                    <th className="py-2 pr-4">Variable</th>
                    <th className="py-2 pr-4">Default</th>
                    <th className="py-2">Purpose</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-200 text-neutral-700">
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">REQUIRE_USER_API_KEY</td>
                    <td className="py-2 pr-4 font-mono">false</td>
                    <td className="py-2">Set true in production so every /api/v1/* request requires a verified REC-... key.</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">API_KEY_PEPPER</td>
                    <td className="py-2 pr-4 font-mono">(dev secret)</td>
                    <td className="py-2">Secret key used for HMAC-SHA256 hashing of REC-... API keys and OTPs in PostgreSQL.</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">RATE_LIMIT_PER_MIN</td>
                    <td className="py-2 pr-4 font-mono">120</td>
                    <td className="py-2">Sliding 60s Redis request limit enforced per API key.</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">ALLOW_PRIVATE_NETWORK_URLS</td>
                    <td className="py-2 pr-4 font-mono">false</td>
                    <td className="py-2">Keeps SSRF protection active—blocks localhost, 169.254.169.254, and private IPs.</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">SMTP_HOST / PORT / USER</td>
                    <td className="py-2 pr-4 font-mono">(empty)</td>
                    <td className="py-2">Enables real email delivery for OTP registration and the send_email job handler.</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono font-semibold text-primary-600">CORS_ORIGINS</td>
                    <td className="py-2 pr-4 font-mono">localhost:3000</td>
                    <td className="py-2">Comma-separated allowed frontend origins (add your Vercel &amp; custom domains).</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* 3. AUTHENTICATION & API KEYS */}
        <section id="authentication" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Relay Core issues per-user API keys in the format{" "}
            <code className="font-mono font-semibold text-primary-600">REC-XXXXXXXXXXXX</code> (12
            cryptographically random Base58 characters). Plaintext keys are never saved in the
            database—only their{" "}
            <code className="font-mono">HMAC-SHA256</code> digest and a masked preview (e.g.,{" "}
            <code className="font-mono">REC-XXXX••••XXXX</code>) are stored in PostgreSQL.
          </p>

          <h2 id="authentication--headers" data-toc="Sending your API key" className="doc-subtitle">
            Sending your API key
          </h2>
          <p className="text-sm leading-relaxed text-neutral-600">
            Pass your key in either the <code className="font-mono text-primary-600">X-API-Key</code>{" "}
            header or as a <code className="font-mono text-primary-600">Bearer</code> token. For
            browser <code className="font-mono">EventSource</code> SSE connections, pass{" "}
            <code className="font-mono">?api_key=REC-...</code> as a query parameter.
          </p>

          <div id="authentication--example-headers" data-toc="Auth headers" className="doc-example">
            <CodeBlock
              title="Supported Authentication Headers"
              code={`# Option 1: X-API-Key header (recommended)
X-API-Key: REC-XXXXXXXXXXXX

# Option 2: Authorization Bearer header
Authorization: Bearer REC-XXXXXXXXXXXX

# Option 3: SSE EventSource query string
GET /api/v1/stream?api_key=REC-XXXXXXXXXXXX`}
            />
          </div>

          <h2 id="authentication--lifecycle" data-toc="Verification & revocation" className="doc-subtitle">
            How verification, caching, and revocation work
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {[
              [
                "1. OTP activation gate",
                "Keys generated during registration remain inactive until the user verifies their 6-digit email OTP.",
              ],
              [
                "2. Redis 60s verification cache",
                "Valid REC-... hashes are cached in Redis (auth:apikey:<hash>) for fast sub-millisecond verification.",
              ],
              [
                "3. Instant revocation",
                "Revoking a key in the Control Plane or via POST /api/v1/keys/{id}/revoke sets revoked_at and purges the Redis cache immediately.",
              ],
              [
                "4. Strict tenant isolation",
                "Every job, DAG, schedule, report, and DLQ entry is scoped by user_id—users can never read or cancel another user's tasks.",
              ],
            ].map(([title, body]) => (
              <div key={title} className="rounded-xl border border-neutral-200 bg-white p-4">
                <div className="flex items-center gap-2 text-xs font-bold text-neutral-950">
                  <Lock className="h-3.5 w-3.5 text-primary-500" />
                  {title}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-neutral-600">{body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* 4. CONNECTING APPS */}
        <section id="connect-apps" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            External apps treat Relayo as an HTTP orchestration brain hosted on Azure (24/7). Your
            backend submits jobs with{" "}
            <code className="font-mono text-primary-600">X-API-Key: REC-XXXXXXXXXXXX</code>, returns
            immediately to your user, and optionally receives a signed webhook POST at your{" "}
            <code className="font-mono text-primary-600">callback_url</code>.
          </p>

          <h2 id="connect-apps--sdks" data-toc="Languages & Frameworks" className="doc-subtitle">
            Connect from any language, framework, or library
          </h2>
          <p className="mb-3 text-xs leading-relaxed text-neutral-600">
            Select your stack below. Set{" "}
            <code className="font-mono text-primary-600">RELAYO_API_URL</code> to your Relay Core
            server URL and <code className="font-mono text-primary-600">RELAYO_API_KEY</code> to
            your <code className="font-mono text-primary-600">REC-XXXXXXXXXXXX</code> key.
          </p>
          <div id="connect-apps--example-sdks" data-toc="Client code examples" className="doc-example">
            <MultiLangConnectTabs />
          </div>

          <h2 id="connect-apps--webhooks" data-toc="Verify webhook signatures" className="doc-subtitle">
            Verify outbound callback signatures
          </h2>
          <p className="text-xs leading-relaxed text-neutral-600">
            When <code className="font-mono">WEBHOOK_SECRET</code> is configured, every{" "}
            <code className="font-mono">send_webhook</code> and{" "}
            <code className="font-mono">callback_url</code> POST includes an{" "}
            <code className="font-mono text-primary-600">X-Webhook-Signature: sha256=...</code>{" "}
            header so your app can verify authenticity using constant-time comparison.
          </p>
          <div id="connect-apps--example-1" data-toc="Verify X-Webhook-Signature" className="doc-example">
            <CodeBlock
              title="Verify X-Webhook-Signature in Node.js"
              code={`import crypto from "node:crypto";

export function verifyWebhookSignature(rawBody: string, signatureHeader: string, secret: string) {
  const expected = "sha256=" + crypto.createHmac("sha256", secret).update(rawBody).digest("hex");
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(signatureHeader));
}`}
            />
          </div>
        </section>

        {/* 5. WORKFLOWS, DAGS & SCHEDULES */}
        <section id="workflows-dags" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Beyond single background jobs, Relay Core coordinates delayed retries, idempotent
            submissions, multi-parent Directed Acyclic Graphs (DAGs), and recurring cron tasks.
          </p>

          <h2 id="workflows-dags--dag" data-toc="Multi-stage DAGs" className="doc-subtitle">
            Multi-stage DAG pipelines
          </h2>
          <p className="text-xs leading-relaxed text-neutral-600">
            Submit an entire pipeline in one atomic request to{" "}
            <code className="font-mono text-primary-600">POST /api/v1/dags</code>. Relay Core runs
            topological sorting and rejects cycles immediately with{" "}
            <code className="font-mono">400 CYCLE_DETECTED</code>. Child nodes start in{" "}
            <code className="font-mono">WAITING_FOR_DEPS</code> and unlock automatically when all
            parents complete—receiving upstream outputs in{" "}
            <code className="font-mono">parent_results</code>.
          </p>
          <div id="workflows-dags--example-dag" data-toc="Submit a Diamond DAG" className="doc-example">
            <CodeBlock
              title="POST /api/v1/dags (Extract -> Enrich + Score -> Publish Report)"
              code={`curl -X POST https://your-relayo-domain/api/v1/dags \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: REC-XXXXXXXXXXXX" \\
  -d '{
    "nodes": [
      { "key": "extract", "job_type": "pipeline_step", "payload": { "step_name": "extract" } },
      { "key": "enrich", "job_type": "pipeline_step", "payload": { "step_name": "enrich" }, "depends_on": ["extract"] },
      { "key": "score", "job_type": "cpu_heavy_task", "payload": { "iterations": 80000, "rounds": 2 }, "depends_on": ["extract"] },
      { "key": "publish", "job_type": "generate_report", "payload": { "report_name": "daily_kpi", "format": "csv" }, "depends_on": ["enrich", "score"] }
    ]
  }'`}
            />
          </div>

          <h2 id="workflows-dags--idempotency" data-toc="Idempotency & delays" className="doc-subtitle">
            Idempotency, priority &amp; delayed jobs
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {[
              {
                title: "Priority (0–100)",
                desc: "Higher numeric priority pops first from your user ZSET; equal priorities break deterministically in FIFO order.",
              },
              {
                title: "Idempotency keys",
                desc: "Send idempotency_key (e.g. invoice-8421). Concurrent duplicates return 200 OK with deduplicated: true without re-queueing.",
              },
              {
                title: "Delayed & Cron",
                desc: "Use delay_seconds / run_at for one-off delays, or POST /api/v1/schedules for cron expressions like */5 * * * *.",
              },
            ].map((item) => (
              <div key={item.title} className="rounded-xl border border-neutral-200 bg-[#f8faf9] p-4">
                <div className="flex items-center gap-1.5 text-xs font-bold text-neutral-950">
                  <Layers3 className="h-3.5 w-3.5 text-primary-500" />
                  {item.title}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-neutral-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* 6. HANDLERS */}
        <section id="handlers" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Relay Core ships with six production task handlers. Test-only chaos handlers are disabled
            in production (<code className="font-mono">ENABLE_TEST_HANDLERS=false</code>). Inspect
            active handlers anytime via <code className="font-mono">GET /api/v1/capabilities</code>.
          </p>

          <h2 id="handlers--details" data-toc="Handler catalog" className="doc-subtitle">
            Handler catalog
          </h2>
          <div className="space-y-4">
            {[
              {
                name: "http_request",
                desc: "Calls any public HTTP/HTTPS endpoint with method, headers, query params, JSON body, and expected_statuses (SSRF-protected).",
                sample: `{"url": "https://api.example.com/v1/sync", "method": "POST", "json": {"batch": 42}, "expected_statuses": [200, 202]}`,
              },
              {
                name: "send_webhook",
                desc: "Delivers JSON webhook payloads signed with HMAC-SHA256 (X-Webhook-Signature) if secret or WEBHOOK_SECRET is provided.",
                sample: `{"url": "https://partner.example.com/hooks", "body": {"event": "invoice.paid"}, "timeout_sec": 10}`,
              },
              {
                name: "generate_report",
                desc: "Exports real CSV or JSON files from payload records, a public source_url, or upstream DAG parent_results, returning a download_url.",
                sample: `{"report_name": "monthly_orders", "format": "csv", "records": [{"order": "A10", "amount": 120.5}]}`,
              },
              {
                name: "send_email",
                desc: "Sends transactional emails via SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD without blocking the async worker loop.",
                sample: `{"to": "customer@example.com", "subject": "Order Confirmed", "body": "Your receipt is ready."}`,
              },
              {
                name: "cpu_heavy_task",
                desc: "Runs CPU-bound PBKDF2-HMAC-SHA256 computation in asyncio.to_thread so lease heartbeats never stall.",
                sample: `{"iterations": 150000, "rounds": 4}`,
              },
              {
                name: "pipeline_step",
                desc: "Executes a DAG stage, optionally calling a remote step url with upstream parent_results.",
                sample: `{"step_name": "transform_stage", "url": "https://worker.example.com/step", "data": {"region": "us"}}`,
              },
            ].map((h) => (
              <div key={h.name} className="rounded-xl border border-neutral-200 bg-white p-5">
                <div className="flex items-center justify-between gap-2">
                  <code className="rounded-sm bg-primary-50 px-2.5 py-1 font-mono text-xs font-bold text-primary-600">
                    {h.name}
                  </code>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-neutral-600">{h.desc}</p>
                <pre className="mt-3 overflow-x-auto rounded-lg bg-[#202b32] p-3 font-mono text-xs text-[#e8eef0]">
                  {h.sample}
                </pre>
              </div>
            ))}
          </div>
        </section>

        {/* 7. API REFERENCE */}
        <section id="api-reference" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            All <code className="font-mono">/api/v1/*</code> resource endpoints accept and return
            JSON, enforce <code className="font-mono">X-API-Key: REC-XXXXXXXXXXXX</code> in
            multi-tenant mode, and return structured errors.
          </p>

          <h2 id="api-reference--quickstart" data-toc="Quickstart: Send Your First Job" className="doc-subtitle">
            Quickstart: Send Your First Job
          </h2>
          <p className="text-xs leading-relaxed text-neutral-600">
            Send a background task to <code className="font-mono text-primary-600">POST /api/v1/jobs</code>{" "}
            with your <code className="font-mono text-primary-600">X-API-Key</code> header and an{" "}
            <code className="font-mono text-primary-600">idempotency_key</code> so retries never create
            duplicate work.
          </p>
          <div id="api-reference--example-quickstart" data-toc="First job snippets" className="doc-example">
            <ApiQuickstartTabs />
          </div>
          <div id="api-reference--example-202" className="doc-example">
            <CodeBlock
              title="202 Accepted JSON Response (or 200 OK if deduplicated)"
              language="json"
              code={`{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "job_type": "generate_report",
  "status": "QUEUED",
  "priority": 20,
  "idempotency_key": "daily-summary-2026-12-25",
  "attempts": 0,
  "max_retries": 3,
  "deduplicated": false,
  "created_at": "2026-12-25T10:00:00Z"
}`}
            />
          </div>
          <p className="text-xs leading-relaxed text-neutral-600">
            Relay Core responds with <code className="font-mono font-semibold text-primary-600">202 Accepted</code>{" "}
            when a new job is enqueued. If a job with the same{" "}
            <code className="font-mono">idempotency_key</code> already exists for your tenant, it returns{" "}
            <code className="font-mono font-semibold text-primary-600">200 OK</code> with{" "}
            <code className="font-mono">&quot;deduplicated&quot;: true</code> and returns the existing job.
          </p>

          <h2 id="api-reference--details" data-toc="Endpoints" className="doc-subtitle">
            Endpoints
          </h2>
          <div
            id="api-reference--auth-notes"
            data-toc="Auth & security notes"
            className="rounded-xl border border-neutral-200 bg-[#f8faf9] p-4"
          >
            <div className="flex items-center gap-2 text-xs font-bold text-neutral-950">
              <ShieldCheck className="h-4 w-4 text-primary-500" />
              Authentication &amp; Security Notes
            </div>
            <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-neutral-700">
              <li>
                <strong className="text-neutral-950">Pre-auth endpoints (no API key required):</strong>{" "}
                <code className="font-mono text-primary-600">POST /api/v1/auth/register</code> and{" "}
                <code className="font-mono text-primary-600">POST /api/v1/auth/verify-otp</code>{" "}
                (along with public <code className="font-mono">GET /health</code> and{" "}
                <code className="font-mono">GET /api/v1/capabilities</code>).
              </li>
              <li>
                <strong className="text-neutral-950">Tenant-scoped endpoints (require header{" "}
                <code className="font-mono text-primary-600">X-API-Key: REC-XXXXXXXXXXXX</code>):</strong>{" "}
                All other <code className="font-mono">/api/v1/*</code> endpoints. Data, queues, reports,
                and SSE events are strictly isolated per tenant.
              </li>
              <li>
                <strong className="text-neutral-950">Admin-only endpoint (requires server master{" "}
                <code className="font-mono text-primary-600">API_KEY</code>, not tenant{" "}
                <code className="font-mono">REC-...</code> keys):</strong>{" "}
                <code className="font-mono text-primary-600">GET /metrics</code> exposes cluster-wide
                Prometheus metrics and rejects tenant keys with <code className="font-mono">403 Forbidden</code>.
              </li>
            </ul>
          </div>

          <div className="overflow-x-auto rounded-xl border border-neutral-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600">
                <tr className="border-b border-neutral-200">
                  <th className="px-4 py-3">Method &amp; Endpoint</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Description</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-200 bg-white text-neutral-700">
                {[
                  ["POST /api/v1/auth/register", "200", "Register with name & email; sends Email #1 with 6-digit verification OTP", null],
                  ["POST /api/v1/auth/verify-otp", "200 / 400", "Verify OTP, generate REC-XXXXXXXXXXXX key, and send Email #2 with the key", null],
                  ["POST /api/v1/auth/verify-key", "200 / 401", "Verify REC-... key from Dashboard popup and activate 3 tenant workers", null],
                  ["GET /api/v1/keys", "200", "List user API keys with generated, last-used, and revoked timestamps", null],
                  ["POST /api/v1/keys", "201", "Generate an additional REC-XXXXXXXXXXXX API key (raw key shown once)", null],
                  ["POST /api/v1/keys/{id}/revoke", "200", "Revoke an API key and invalidate its Redis cache immediately", null],
                  ["POST /api/v1/jobs", "202 / 200", "Submit job (returns 200 OK if deduplicated via idempotency_key)", null],
                  ["GET /api/v1/jobs", "200", "List & filter tenant jobs (?status=QUEUED&search=order&limit=50)", null],
                  ["GET /api/v1/jobs/{id}", "200 / 404", "Inspect job state, payload, result, and DAG parents/children", null],
                  ["POST /api/v1/jobs/{id}/cancel", "200 / 409", "Cancel PENDING, WAITING_FOR_DEPS, SCHEDULED, QUEUED, or RETRYING job", null],
                  ["POST /api/v1/dags", "202 / 400", "Submit multi-node DAG with automatic cycle rejection (CYCLE_DETECTED)", null],
                  [
                    "GET /api/v1/reports/{filename}",
                    "200 / 404",
                    "Download CSV or JSON artifact generated by generate_report",
                    "Scoped to the authenticated tenant—requests for another tenant's report return 404.",
                  ],
                  ["POST /api/v1/schedules", "201 / 409", "Create recurring cron (*/5 * * * *) or interval_seconds schedule", null],
                  ["PATCH /api/v1/schedules/{id}/toggle", "200", "Pause or resume an existing recurring schedule", null],
                  ["POST /api/v1/dlq/{id}/replay", "200 / 409", "Re-enqueue a DEAD_LETTER job with reset attempt counter", null],
                  ["DELETE /api/v1/dlq/{id}", "204", "Dismiss a resolved Dead-Letter Queue record", null],
                  ["GET /api/v1/stream", "200 SSE", "Real-time tenant-filtered Server-Sent Events stream for metrics & transitions", null],
                  ["GET /metrics", "200", "Prometheus text exposition metrics (jobs, queue depth, workers, DLQ)", null],
                ].map(([ep, code, desc, note]) => (
                  <tr key={ep}>
                    <td className="px-4 py-2.5 font-mono font-semibold text-primary-600">{ep}</td>
                    <td className="px-4 py-2.5 font-mono text-neutral-600">{code}</td>
                    <td className="px-4 py-2.5">
                      <div>{desc}</div>
                      {note && <div className="mt-1 text-[11px] text-neutral-500">{note}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2 id="api-reference--sse" data-toc="SSE stream" className="doc-subtitle">
            Server-Sent Events (GET /api/v1/stream)
          </h2>
          <p className="text-xs leading-relaxed text-neutral-600">
            Connect with <code className="font-mono text-primary-600">EventSource</code> using{" "}
            <code className="font-mono">?api_key=REC-XXXXXXXXXXXX</code> (or send{" "}
            <code className="font-mono">X-API-Key</code> from a server client) to receive live,
            tenant-filtered <code className="font-mono">metrics_snapshot</code> updates and job
            lifecycle events (<code className="font-mono">job_state_changed</code>,{" "}
            <code className="font-mono">job_lease_reclaimed</code>,{" "}
            <code className="font-mono">worker_heartbeat</code>).
          </p>
          <div id="api-reference--example-sse" data-toc="SSE frame example" className="doc-example">
            <CodeBlock
              title="Example SSE Stream Frames (text/event-stream)"
              language="text"
              code={`id: 1735120800-1
event: job_state_changed
data: {"type":"job_state_changed","timestamp":"2026-12-25T10:00:00Z","data":{"job_id":"550e8400-e29b-41d4-a716-446655440000","job_type":"generate_report","from_status":"QUEUED","to_status":"RUNNING"}}

id: 1735120801-2
event: metrics_snapshot
data: {"timestamp":"2026-12-25T10:00:01Z","queue_depth":0,"throughput_per_sec":1.2,"status_counts":{"QUEUED":0,"RUNNING":1,"COMPLETED":14}}`}
            />
          </div>
          <p className="text-xs leading-relaxed text-neutral-600">
            <strong className="text-neutral-900">Automatic reconnection:</strong> If the stream drops,
            standard <code className="font-mono">EventSource</code> clients automatically reconnect
            after a short backoff (sending <code className="font-mono">Last-Event-ID</code> when an{" "}
            <code className="font-mono">id:</code> is present). Upon reconnect, Relay Core immediately
            emits a fresh <code className="font-mono">metrics_snapshot</code> frame so your UI catches
            up without manual polling.
          </p>

          <h2 id="api-reference--errors" data-toc="Error format" className="doc-subtitle">
            Standard error response format
          </h2>
          <div id="api-reference--example-err" data-toc="Error JSON" className="doc-example">
            <CodeBlock
              title="HTTP 400 / 401 / 404 / 409 / 429 Error Envelope"
              language="json"
              code={`{
  "error": {
    "code": "SSRF_BLOCKED",
    "message": "Blocked private/link-local IP address '169.254.169.254'",
    "field": "callback_url"
  }
}`}
            />
          </div>
          <div className="overflow-x-auto rounded-xl border border-neutral-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600">
                <tr className="border-b border-neutral-200">
                  <th className="px-4 py-2.5">HTTP Status</th>
                  <th className="px-4 py-2.5">Meaning</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-200 bg-white text-neutral-700">
                {[
                  ["400", "Invalid payload, validation error, invalid OTP, SSRF-blocked URL, or DAG cycle detected."],
                  ["401", "Missing, malformed, unverified, or revoked X-API-Key / Bearer token."],
                  ["404", "Requested job, DAG parent, schedule, report file, API key, or DLQ item was not found for your tenant."],
                  ["409", "Resource state conflict (e.g., cancelling a finished job, replaying a non-DLQ job, or duplicate schedule/email)."],
                  ["429", "Per-key sliding-window rate limit exceeded (default 120 requests/minute)."],
                ].map(([status, meaning]) => (
                  <tr key={status}>
                    <td className="px-4 py-2 font-mono font-semibold text-primary-600">{status}</td>
                    <td className="px-4 py-2">{meaning}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* 8. STATE MACHINE */}
        <section id="state-machine" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Every state change passes through a strict domain validator inside PostgreSQL
            transactions. Invalid transitions are rejected outright.
          </p>

          <div id="state-machine--example-1" data-toc="Job Lifecycle Transitions" className="doc-example">
            <CodeBlock
              title="Job Lifecycle Transitions"
              code={`PENDING ──▶ WAITING_FOR_DEPS ──▶ SCHEDULED ──▶ QUEUED ──▶ RUNNING ──▶ COMPLETED
   │                 │               │            │          │
   ▼                 ▼               ▼            ▼          ├──▶ RETRYING (Exponential Backoff + Full Jitter)
CANCELLED        CANCELLED       CANCELLED    CANCELLED      ├──▶ DEAD_LETTER ──(Replay)──▶ QUEUED
                                                             └──▶ QUEUED (Reclaimed if worker lease expires)`}
            />
          </div>

          <h2 id="state-machine--details" data-toc="Reliability guarantees" className="doc-subtitle">
            Reliability guarantees
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[
              "Atomic claiming via FOR UPDATE SKIP LOCKED",
              "15s worker lease TTL renewed every 5s",
              "Full-jitter backoff: uniform(0, min(max, base * 2^attempt))",
            ].map((item) => (
              <div
                key={item}
                className="flex items-start gap-2 rounded-xl border border-neutral-200 bg-neutral-50 p-3.5 text-xs font-medium text-neutral-800"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#22c55e]" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </section>

        {/* 9. VERCEL + AZURE DEPLOYMENT */}
        <section id="deployment" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Relayo is designed so you can host the unified web app (<code className="font-mono">frontend/</code>)
            on <strong>Vercel</strong> and run the <strong>Relay Core</strong> engine 24/7 inside
            Docker on an <strong>Azure Linux VM</strong> (or Azure Container Apps).
          </p>

          <h2 id="deployment--azure" data-toc="Azure engine setup" className="doc-subtitle">
            1. Azure 24/7 Engine (.env)
          </h2>
          <div id="deployment--example-azure" data-toc="Azure .env" className="doc-example">
            <CodeBlock
              title="Production .env on Azure VM"
              code={`# Set true so all /api/v1/* endpoints require a verified REC-... key
REQUIRE_USER_API_KEY=true
API_KEY_PEPPER=<generate-64-char-random-secret>
ALLOW_PRIVATE_NETWORK_URLS=false
RATE_LIMIT_PER_MIN=120
CORS_ORIGINS=https://your-app.vercel.app`}
            />
          </div>

          <h2 id="deployment--vercel" data-toc="Vercel frontend setup" className="doc-subtitle">
            2. Vercel Frontend Environment Variable
          </h2>
          <div className="rounded-xl border border-neutral-200 bg-[#f8faf9] p-4 text-xs text-neutral-700">
            Set Root Directory to <code className="font-mono font-semibold">frontend</code> on Vercel and configure:
            <ul className="mt-2 list-disc space-y-1 pl-5 font-mono text-[11px] text-primary-700">
              <li>NEXT_PUBLIC_API_URL=https://your-relayo-domain</li>
            </ul>
          </div>
        </section>

        {/* 10. BENCHMARKS & SCALING */}
        <section id="benchmarks" className="doc-article">
          <p className="text-sm leading-relaxed text-neutral-600">
            Relay Core isolates every <code className="font-mono">REC-...</code> tenant into its own
            Redis priority ZSET (<code className="font-mono">sched:ready:user:&lt;id&gt;</code>)
            with <strong>3 dedicated concurrent execution slots</strong> and fair round-robin
            claiming—so a heavy burst from one user never starves other users. Run the included load
            test yourself with <code className="font-mono">scripts/benchmark.py</code>:
          </p>

          <div id="benchmarks--example-1" data-toc="Run Load Benchmark" className="doc-example">
            <CodeBlock
              title="Run Load Benchmark"
              code={`python scripts/benchmark.py --jobs 600 --concurrency 40`}
            />
          </div>

          <h2 id="benchmarks--details" data-toc="Benchmark results" className="doc-subtitle">
            Benchmark results
          </h2>
          <div className="overflow-x-auto rounded-xl border border-neutral-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-50 text-neutral-600">
                <tr className="border-b border-neutral-200">
                  <th className="px-4 py-3">Workload</th>
                  <th className="px-4 py-3">Submit Throughput</th>
                  <th className="px-4 py-3">E2E Throughput</th>
                  <th className="px-4 py-3">E2E Latency (p50 / p95 / p99)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-200 bg-white text-neutral-800">
                <tr>
                  <td className="px-4 py-3 font-medium">300 jobs · 30 clients</td>
                  <td className="px-4 py-3 font-mono font-semibold text-primary-600">312.19 jobs/s</td>
                  <td className="px-4 py-3 font-mono font-semibold text-primary-600">144.77 jobs/s</td>
                  <td className="px-4 py-3 font-mono">37.25 / 128.36 / 303.37 ms</td>
                </tr>
                <tr>
                  <td className="px-4 py-3 font-medium">600 jobs · 40 clients</td>
                  <td className="px-4 py-3 font-mono font-semibold text-primary-600">471.05 jobs/s</td>
                  <td className="px-4 py-3 font-mono font-semibold text-primary-600">166.56 jobs/s</td>
                  <td className="px-4 py-3 font-mono">17.17 / 81.69 / 100.00 ms</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="pt-2">
            <Link
              href="/"
              className="text-xs font-semibold text-primary-500 hover:text-primary-600"
            >
              &larr; Back to Landing Page
            </Link>
          </div>
        </section>
      </DocsWorkspace>

      <Footer />
    </div>
  );
}
