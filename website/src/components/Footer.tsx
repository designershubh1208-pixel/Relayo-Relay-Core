import Link from "next/link";

const CONSOLE_URL = process.env.NEXT_PUBLIC_CONSOLE_URL || "http://localhost:3000";
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function Footer() {
  return (
    <footer className="border-t border-neutral-200 bg-lightBg">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <div>
              <span className="text-base font-bold text-neutral-950">Relayo</span>
            </div>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-neutral-600">
              Self-hosted Distributed Task Scheduler &amp; Worker Engine powered by Relay Core,
              PostgreSQL 16, Redis 7, and FastAPI. Built for atomic job claiming, DAG workflows,
              cron schedules, and effortless Docker deployment.
            </p>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-900">
              Documentation
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-neutral-600">
              <li>
                <Link href="/docs#quickstart" className="hover:text-primary-500">
                  Docker Quickstart
                </Link>
              </li>
              <li>
                <Link href="/docs#connect-apps" className="hover:text-primary-500">
                  Connect Your Web App
                </Link>
              </li>
              <li>
                <Link href="/docs#handlers" className="hover:text-primary-500">
                  Built-in Handlers
                </Link>
              </li>
              <li>
                <Link href="/docs#api-reference" className="hover:text-primary-500">
                  REST API &amp; SSE
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-900">
              Live Services
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-neutral-600">
              <li>
                <a href={CONSOLE_URL} target="_blank" rel="noreferrer" className="hover:text-primary-500">
                  Control Plane (:3000)
                </a>
              </li>
              <li>
                <a href={`${API_URL}/docs`} target="_blank" rel="noreferrer" className="hover:text-primary-500">
                  Swagger API Docs (:8000)
                </a>
              </li>
              <li>
                <a href={`${API_URL}/metrics`} target="_blank" rel="noreferrer" className="hover:text-primary-500">
                  Prometheus /metrics
                </a>
              </li>
              <li>
                <a href={`${API_URL}/health`} target="_blank" rel="noreferrer" className="hover:text-primary-500">
                  Relay Core Healthcheck
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-neutral-200 pt-6 text-xs text-neutral-600">
          <span>Relayo · Relay Core · PostgreSQL 16 + Redis 7 + FastAPI + Next.js</span>
          <span>Self-hosted with Docker</span>
        </div>
      </div>
    </footer>
  );
}
