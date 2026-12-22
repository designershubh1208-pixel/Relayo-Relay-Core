"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, KeyRound, LogOut, Menu, Plus, RefreshCw, X } from "lucide-react";
import {
  clearStoredAuth,
  enforceInactivityTimeout,
  fetchApiKeys,
  fetchAuthMe,
  fetchCapabilities,
  fetchDlq,
  fetchJobs,
  fetchMetrics,
  fetchSchedules,
  fetchWorkers,
  getActiveAuthToken,
  getApiBaseUrl,
  getStoredApiKey,
  getStoredSessionToken,
  setStoredApiKey,
  setStoredSessionToken,
  verifyApiKey,
  type ApiKeyItem,
  type AuthMeResponse,
  type DeadLetterEntry,
  type EngineCapabilities,
  type Job,
  type MetricsSnapshot,
  type ScheduleItem,
  type VerifyKeyResponse,
  type WorkerInfo,
} from "@/lib/api";
import { ApiKeysPanel } from "@/components/ApiKeysPanel";
import { DagViewer } from "@/components/DagViewer";
import { DlqTable } from "@/components/DlqTable";
import { JobsTable } from "@/components/JobsTable";
import { JobSubmitPanel } from "@/components/JobSubmitPanel";
import { MetricsOverview } from "@/components/MetricsOverview";
import { SchedulesPanel } from "@/components/SchedulesPanel";
import { Sidebar, type NavTab } from "@/components/Sidebar";
import { ThroughputChart, type TelemetryPoint } from "@/components/ThroughputChart";
import { WorkerGrid } from "@/components/WorkerGrid";

const TAB_TITLES: Record<NavTab, { title: string; subtitle: string }> = {
  overview: {
    title: "System Overview",
    subtitle: "Live throughput, queue depth, worker health, and recent executions",
  },
  jobs: {
    title: "Jobs Ledger",
    subtitle: "Inspect payloads, execution results, report artifacts, and cancel pending tasks",
  },
  dags: {
    title: "DAG Pipelines",
    subtitle: "Multi-stage dependency workflows and topological execution status",
  },
  schedules: {
    title: "Recurring Schedules",
    subtitle: "Automated cron expressions and fixed-interval task triggers",
  },
  workers: {
    title: "Worker Cluster",
    subtitle: "Distributed worker pool concurrency utilization and Redis lease heartbeats",
  },
  dlq: {
    title: "Dead-Letter Queue",
    subtitle: "Failed tasks awaiting inspection, replay, or dismissal",
  },
  keys: {
    title: "API Keys",
    subtitle: "Generate, inspect, and revoke REC-XXXXXXXXXXXX workspace keys",
  },
};

export default function DashboardPage() {
  const [activeTab, setActiveTab] = useState<NavTab>("overview");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [dispatchOpen, setDispatchOpen] = useState(false);

  const [metrics, setMetrics] = useState<MetricsSnapshot | null>(null);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);
  const [workers, setWorkers] = useState<WorkerInfo[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [dlq, setDlq] = useState<DeadLetterEntry[]>([]);
  const [schedules, setSchedules] = useState<ScheduleItem[]>([]);
  const [capabilities, setCapabilities] = useState<EngineCapabilities | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [sseConnected, setSseConnected] = useState(false);
  const [recentEvents, setRecentEvents] = useState<string[]>([]);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [showAuthInput, setShowAuthInput] = useState(false);
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [connectedUser, setConnectedUser] = useState<VerifyKeyResponse | AuthMeResponse | null>(null);
  const [sessionToken, setSessionToken] = useState("");
  const [authRedirecting, setAuthRedirecting] = useState(false);
  const [connectPopupOpen, setConnectPopupOpen] = useState(false);
  const [connectKeyDraft, setConnectKeyDraft] = useState("");
  const [connectBusy, setConnectBusy] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [workerBanner, setWorkerBanner] = useState<string | null>(null);

  const filterRef = useRef(statusFilter);
  const searchRef = useRef(searchQuery);
  filterRef.current = statusFilter;
  searchRef.current = searchQuery;

  const handleLogout = useCallback(() => {
    clearStoredAuth();
    setApiKeyInput("");
    setSessionToken("");
    setConnectedUser(null);
    setApiKeys([]);
    setConnectKeyDraft("");
    setWorkerBanner(null);
    setAuthRedirecting(true);
    window.location.href = "/login";
  }, []);

  useEffect(() => {
    const expiredByInactivity = enforceInactivityTimeout();
    const stored = getStoredApiKey();
    const sess = getStoredSessionToken();
    setApiKeyInput(stored);
    setSessionToken(sess);
    setConnectKeyDraft(stored);
    const params = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
    const wantsConnect = params?.get("connect") === "1";

    fetchCapabilities()
      .then((cap) => {
        setCapabilities(cap);
        if (!stored && !sess && (cap.require_user_api_key || expiredByInactivity)) {
          if (wantsConnect) {
            setConnectPopupOpen(true);
          } else {
            setAuthRedirecting(true);
            window.location.replace("/login");
          }
        } else if (wantsConnect && !stored && !sess) {
          setConnectPopupOpen(true);
        }
      })
      .catch(() => {
        if (wantsConnect) setConnectPopupOpen(true);
      });

    if (sess) {
      fetchAuthMe()
        .then((me) => setConnectedUser(me))
        .catch(() => {
          setStoredSessionToken("");
          setSessionToken("");
          if (!stored) {
            setAuthRedirecting(true);
            window.location.replace("/login");
          }
        });
    } else if (stored.startsWith("REC-")) {
      verifyApiKey(stored)
        .then((res) => setConnectedUser(res))
        .catch((err) => {
          setStoredApiKey("");
          setApiKeyInput("");
          setConnectedUser(null);
          setConnectKeyDraft("");
          setConnectError(
            err instanceof Error
              ? err.message
              : "Stored REC API key is invalid or revoked. Please enter an active key."
          );
          setConnectPopupOpen(true);
        });
    }
  }, []);

  const refreshData = useCallback(async () => {
    try {
      const token = getActiveAuthToken();
      const [m, w, j, d, s, k] = await Promise.all([
        fetchMetrics(),
        fetchWorkers(),
        fetchJobs(filterRef.current, 100, searchRef.current),
        fetchDlq(),
        fetchSchedules(),
        token ? fetchApiKeys().catch(() => []) : Promise.resolve([]),
      ]);
      setMetrics(m);
      setWorkers(w);
      setJobs(j.items);
      setDlq(d);
      setSchedules(s);
      setApiKeys(k);
    } catch {
      // ignore transient network errors during reload
    }
  }, []);

  const handleVerifyPopupSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const candidate = connectKeyDraft.trim();
    if (!candidate) return;
    setConnectBusy(true);
    setConnectError(null);
    try {
      const res = await verifyApiKey(candidate);
      setStoredApiKey(candidate);
      setApiKeyInput(candidate);
      setConnectedUser(res);
      setConnectPopupOpen(false);
      setWorkerBanner(
        `Verified ${res.key_preview} for ${res.name} — ${res.worker_slots} dedicated Relay Core workers started.`
      );
      if (typeof window !== "undefined" && window.location.search.includes("connect=1")) {
        window.history.replaceState({}, "", window.location.pathname);
      }
      refreshData();
    } catch (err) {
      setConnectError(err instanceof Error ? err.message : "API key verification failed");
    } finally {
      setConnectBusy(false);
    }
  };

  useEffect(() => {
    refreshData();
  }, [refreshData, statusFilter, searchQuery]);

  useEffect(() => {
    const token = getActiveAuthToken();
    const sseUrl = token
      ? `${getApiBaseUrl()}/api/v1/stream?api_key=${encodeURIComponent(token)}`
      : `${getApiBaseUrl()}/api/v1/stream`;
    const es = new EventSource(sseUrl);

    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);

    const handleSnapshot = (event: MessageEvent) => {
      try {
        const snap = JSON.parse(event.data) as MetricsSnapshot;
        setMetrics(snap);
        const label = new Date(snap.timestamp).toLocaleTimeString([], {
          hour12: false,
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        });
        setHistory((prev) => [
          ...prev.slice(-29),
          {
            time: label,
            throughput: snap.throughput_per_sec,
            queued: snap.queue_depth,
            running: snap.status_counts?.RUNNING ?? 0,
          },
        ]);
      } catch {
        // ignore malformed event
      }
    };

    const handleStateEvent = (event: MessageEvent) => {
      try {
        const parsed = JSON.parse(event.data);
        const d = parsed.data ?? parsed;
        const summary = `${d.job_type ?? "job"} ${String(d.job_id ?? "").slice(0, 8)}: ${d.from_status ?? "?"} -> ${d.to_status ?? "?"}`;
        setRecentEvents((prev) => [summary, ...prev.slice(0, 9)]);
      } catch {
        // ignore
      }
      refreshData();
    };

    const handleHeartbeatEvent = () => {
      fetchWorkers().then(setWorkers).catch(() => {});
    };

    es.addEventListener("metrics_snapshot", handleSnapshot);
    es.addEventListener("job_state_changed", handleStateEvent);
    es.addEventListener("job_lease_reclaimed", handleStateEvent);
    es.addEventListener("worker_heartbeat", handleHeartbeatEvent);

    const fallbackInterval = setInterval(refreshData, 4000);

    return () => {
      clearInterval(fallbackInterval);
      es.close();
    };
  }, [refreshData, apiKeyInput, sessionToken]);

  const activeKeysCount = apiKeys.filter((k) => !k.revoked_at).length;
  const sessionHasNoActiveKeys = Boolean(sessionToken && connectedUser && activeKeysCount === 0);
  const dagNodesCount = jobs.filter((j) => j.depends_on.length > 0 || j.children.length > 0).length;
  const activeJobsCount =
    (metrics?.status_counts?.QUEUED ?? 0) +
    (metrics?.status_counts?.RUNNING ?? 0) +
    (metrics?.status_counts?.RETRYING ?? 0);

  const tabMeta = TAB_TITLES[activeTab];

  if (authRedirecting) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f7f7f5] text-xs font-medium text-[#56636b]">
        Redirecting to login...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[#f7f7f5] text-[#20292e]">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        counts={{
          activeJobs: activeJobsCount,
          dagNodes: dagNodesCount,
          schedules: schedules.length,
          workers: workers.filter((w) => w.status === "ACTIVE").length,
          dlq: dlq.length,
          keys: activeKeysCount,
        }}
        capabilities={capabilities}
        connectedUser={connectedUser}
        onDisconnect={handleLogout}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#dce1e3] bg-white/95 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-[#dce1e3] bg-[#f8faf9] p-2 text-[#20292e] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <h1 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111] sm:text-xl">
                {tabMeta.title}
              </h1>
              <p className="hidden text-xs text-[#56636b] sm:block">{tabMeta.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {showAuthInput && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setStoredApiKey(apiKeyInput);
                  setShowAuthInput(false);
                  refreshData();
                }}
                className="flex items-center gap-1.5"
              >
                <input
                  type="password"
                  placeholder="API Key"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  className="w-32 rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-2.5 py-1.5 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-[#111111] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#38505d]"
                >
                  Save
                </button>
              </form>
            )}

            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#dce1e3] bg-[#f8faf9] px-3 py-1 text-[11px] font-semibold text-[#56636b]">
              <span
                className={`h-2 w-2 rounded-full ${
                  sseConnected ? "bg-[#39805f]" : "bg-[#d97706]"
                }`}
              />
              <span className="hidden sm:inline">{sseConnected ? "Relay Core Live" : "Reconnecting"}</span>
            </span>

            <button
              type="button"
              onClick={() => {
                setConnectKeyDraft(apiKeyInput);
                setConnectError(null);
                setConnectPopupOpen(true);
              }}
              title="Connect / Verify REC API Key"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#cbd3d6] bg-white px-3 py-1.5 text-xs font-semibold text-[#20292e] transition hover:bg-[#e9edec]"
            >
              <KeyRound className="h-3.5 w-3.5 text-[#385b70]" />
              <span className="hidden md:inline">
                {connectedUser?.key_preview
                  ? connectedUser.key_preview
                  : sessionToken
                    ? "Email Session"
                    : "Connect Key"}
              </span>
            </button>

            <button
              type="button"
              onClick={refreshData}
              title="Refresh data"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#cbd3d6] bg-white p-2 text-[#20292e] transition hover:bg-[#e9edec]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>

            <button
              type="button"
              onClick={() => {
                if (sessionHasNoActiveKeys) {
                  setActiveTab("keys");
                  setWorkerBanner(
                    "Generate a new REC-... API key first to activate and dispatch tasks to your workers."
                  );
                  return;
                }
                setDispatchOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#111111] bg-[#111111] px-4 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-[#38505d]"
            >
              <Plus className="h-3.5 w-3.5" /> Dispatch Task
            </button>

            {(connectedUser || sessionToken || apiKeyInput) && (
              <button
                type="button"
                onClick={handleLogout}
                title="Logout"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-1.5 text-xs font-semibold text-[#991b1b] transition hover:bg-[#fae2e2]"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Logout</span>
              </button>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-5 p-4 sm:p-6 lg:p-8">
          {sessionHasNoActiveKeys && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[12px] border border-[#f5d0a9] bg-[#fff8ef] px-4 py-3 text-xs text-[#8a4b08]">
              <span>
                You are signed in, but have no active <code className="font-mono font-semibold">REC-...</code> API key. Generate a REC key in the <strong>API Keys</strong> section whenever you want to use the workers.
              </span>
              <button
                type="button"
                onClick={() => setActiveTab("keys")}
                className="rounded-full border border-[#8a4b08] bg-[#8a4b08] px-3.5 py-1.5 text-[11px] font-semibold text-white hover:bg-[#6e3a05]"
              >
                Generate API Key &rarr;
              </button>
            </div>
          )}

          {workerBanner && (
            <div className="flex items-center justify-between gap-3 rounded-[12px] border border-[#bddbc9] bg-[#edf6f1] px-4 py-3 text-xs font-medium text-[#265c42]">
              <span className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {workerBanner}
              </span>
              <button
                type="button"
                onClick={() => setWorkerBanner(null)}
                className="rounded p-1 hover:bg-[#dff0e6]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <MetricsOverview metrics={metrics} />

          {activeTab === "overview" && (
            <>
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                <div className="lg:col-span-2">
                  <ThroughputChart history={history} />
                </div>
                <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
                  <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
                    Live Transition Feed
                  </h2>
                  <p className="mb-3 text-xs text-[#56636b]">Real-time state machine events</p>
                  {recentEvents.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-14 text-center text-xs text-[#56636b]">
                      Listening for state transitions...
                    </div>
                  ) : (
                    <ul className="space-y-1.5 font-mono text-[11px]">
                      {recentEvents.map((ev, i) => (
                        <li
                          key={`${ev}-${i}`}
                          className="truncate rounded-lg border border-[#dce1e3] bg-[#f8faf9] px-3 py-2 text-[#20292e]"
                        >
                          {ev}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <WorkerGrid workers={workers} />

              <JobsTable
                jobs={jobs}
                statusFilter={statusFilter}
                searchQuery={searchQuery}
                onFilterChange={setStatusFilter}
                onSearchChange={setSearchQuery}
                onChanged={refreshData}
                compact
                onViewAll={() => setActiveTab("jobs")}
              />
            </>
          )}

          {activeTab === "jobs" && (
            <JobsTable
              jobs={jobs}
              statusFilter={statusFilter}
              searchQuery={searchQuery}
              onFilterChange={setStatusFilter}
              onSearchChange={setSearchQuery}
              onChanged={refreshData}
            />
          )}

          {activeTab === "dags" && <DagViewer jobs={jobs} />}

          {activeTab === "schedules" && (
            <SchedulesPanel schedules={schedules} onChanged={refreshData} />
          )}

          {activeTab === "workers" && <WorkerGrid workers={workers} />}

          {activeTab === "dlq" && <DlqTable entries={dlq} onChanged={refreshData} />}

          {activeTab === "keys" && (
            <ApiKeysPanel
              keys={apiKeys}
              hasTenantKey={Boolean(connectedUser || sessionToken || apiKeyInput.startsWith("REC-"))}
              activeKeyPreview={connectedUser?.key_preview ?? null}
              onOpenConnect={() => {
                setConnectKeyDraft(apiKeyInput);
                setConnectError(null);
                setConnectPopupOpen(true);
              }}
              onChanged={refreshData}
              onActiveKeyRevoked={(keyPreview) => {
                if (sessionToken) {
                  setStoredApiKey("");
                  setApiKeyInput("");
                  setWorkerBanner(
                    `Key ${keyPreview} was revoked. Generate a new REC-... key in API Keys anytime to use the workers.`
                  );
                  refreshData();
                  return;
                }
                setStoredApiKey("");
                setApiKeyInput("");
                setConnectedUser(null);
                setApiKeys([]);
                setConnectKeyDraft("");
                setWorkerBanner(null);
                setConnectError(
                  `Key ${keyPreview} was revoked. Login with Email OTP or enter another active REC-... key.`
                );
                setConnectPopupOpen(true);
              }}
            />
          )}
        </main>
      </div>

      {connectPopupOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#20292e]/45 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-[16px] border border-[#dce1e3] bg-white p-6 shadow-2xl">
            {!capabilities?.require_user_api_key && (
              <button
                type="button"
                onClick={() => setConnectPopupOpen(false)}
                className="absolute right-4 top-4 rounded-lg p-1.5 text-[#56636b] hover:bg-[#f5f6f5] hover:text-[#111111]"
              >
                <X className="h-4 w-4" />
              </button>
            )}
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
                <KeyRound className="h-4 w-4" />
              </div>
              <div>
                <h2 className="font-serif text-xl font-medium tracking-[-0.03em] text-[#111111]">
                  Connect your Relay Core API key
                </h2>
                <p className="text-xs text-[#56636b]">
                  Paste the REC-XXXXXXXXXXXX key from your email and press Enter.
                </p>
              </div>
            </div>

            <form onSubmit={handleVerifyPopupSubmit} className="mt-5 space-y-4">
              <label className="block text-xs font-semibold text-[#20292e]">
                API Key
                <input
                  type="text"
                  autoFocus
                  required
                  placeholder="REC-XXXXXXXXXXXX"
                  value={connectKeyDraft}
                  onChange={(e) => setConnectKeyDraft(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3.5 py-2.5 font-mono text-sm text-[#111111] focus:border-[#385b70] focus:bg-white focus:outline-none"
                />
              </label>

              {connectError && (
                <div className="rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-2 text-xs text-[#991b1b]">
                  {connectError}
                </div>
              )}

              <button
                type="submit"
                disabled={connectBusy}
                className="inline-flex w-full items-center justify-center gap-2 rounded-full border border-[#111111] bg-[#111111] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
              >
                {connectBusy ? "Verifying & Starting 3 Workers..." : "Verify Key & Start Workers"}
                <ArrowRight className="h-4 w-4" />
              </button>

              <div className="flex items-center justify-between gap-2 text-xs text-[#56636b]">
                <Link
                  href="/login"
                  className="font-semibold text-[#111111] hover:underline"
                >
                  Login with Email OTP &rarr;
                </Link>
                <Link
                  href="/register"
                  className="font-semibold text-[#385b70] hover:underline"
                >
                  Create account &rarr;
                </Link>
              </div>

              {!capabilities?.require_user_api_key && (
                <button
                  type="button"
                  onClick={() => setConnectPopupOpen(false)}
                  className="w-full text-center text-xs font-medium text-[#56636b] hover:text-[#111111]"
                >
                  Continue in local admin mode
                </button>
              )}
            </form>
          </div>
        </div>
      )}

      {dispatchOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#20292e]/40 p-4 backdrop-blur-sm">
          <div className="relative max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-[16px] border border-[#dce1e3] bg-white p-2 shadow-2xl">
            <button
              type="button"
              onClick={() => setDispatchOpen(false)}
              className="absolute right-4 top-4 z-10 rounded-lg p-1.5 text-[#56636b] hover:bg-[#f5f6f5] hover:text-[#111111]"
            >
              <X className="h-4 w-4" />
            </button>
            <JobSubmitPanel
              jobTypes={capabilities?.job_types ?? []}
              onSubmitted={() => {
                refreshData();
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
