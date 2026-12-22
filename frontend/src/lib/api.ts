export type JobStatus =
  | "PENDING"
  | "WAITING_FOR_DEPS"
  | "SCHEDULED"
  | "QUEUED"
  | "RUNNING"
  | "COMPLETED"
  | "RETRYING"
  | "DEAD_LETTER"
  | "CANCELLED";

export interface Job {
  id: string;
  job_type: string;
  payload: Record<string, unknown>;
  status: JobStatus;
  priority: number;
  idempotency_key: string | null;
  attempts: number;
  max_retries: number;
  timeout_sec: number | null;
  callback_url: string | null;
  run_at: string;
  locked_by: string | null;
  locked_at: string | null;
  lease_expires_at: string | null;
  last_error: string | null;
  result: Record<string, unknown> | null;
  pending_deps_count: number;
  depends_on: string[];
  children: string[];
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
  deduplicated?: boolean;
}

export interface WorkerInfo {
  worker_id: string;
  status: "ACTIVE" | "DRAINING" | "DEAD";
  concurrency: number;
  active_jobs: number;
  processed_count: number;
  failed_count: number;
  metadata: Record<string, unknown>;
  last_heartbeat_at: string;
  started_at: string;
  is_alive_redis: boolean;
}

export interface DeadLetterEntry {
  id: string;
  job_id: string;
  job_type: string;
  payload: Record<string, unknown>;
  error_message: string;
  error_metadata: Record<string, unknown>;
  attempts: number;
  failed_at: string;
  replayed_at: string | null;
  replay_count: number;
}

export interface ScheduleItem {
  id: string;
  name: string;
  cron_expr: string | null;
  interval_seconds: number | null;
  job_type: string;
  payload: Record<string, unknown>;
  priority: number;
  max_retries: number;
  timeout_sec: number | null;
  callback_url: string | null;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string;
  created_at: string;
}

export interface MetricsSnapshot {
  timestamp: string;
  status_counts: Record<JobStatus, number>;
  queue_depth: number;
  redis_queue_depths: {
    ready: number;
    delayed: number;
  };
  workers: {
    ACTIVE: number;
    DRAINING: number;
    DEAD: number;
    active_jobs: number;
  };
  throughput_per_sec: number;
  completed_last_60s: number;
  dlq_count: number;
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export const INACTIVITY_TIMEOUT_MS = 20 * 24 * 60 * 60 * 1000; // 20 days
const LAST_ACTIVE_STORAGE_KEY = "tasksched_last_active_at";

export function touchSessionActivity(): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(LAST_ACTIVE_STORAGE_KEY, String(Date.now()));
}

export function getStoredApiKey(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem("tasksched_api_key") || "";
}

export function setStoredApiKey(key: string): void {
  if (typeof window === "undefined") return;
  if (key.trim()) {
    window.localStorage.setItem("tasksched_api_key", key.trim());
    touchSessionActivity();
  } else {
    window.localStorage.removeItem("tasksched_api_key");
  }
}

export function getStoredSessionToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem("tasksched_session_token") || "";
}

export function setStoredSessionToken(token: string): void {
  if (typeof window === "undefined") return;
  if (token.trim()) {
    window.localStorage.setItem("tasksched_session_token", token.trim());
    touchSessionActivity();
  } else {
    window.localStorage.removeItem("tasksched_session_token");
  }
}

export function clearStoredAuth(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("tasksched_api_key");
  window.localStorage.removeItem("tasksched_session_token");
  window.localStorage.removeItem(LAST_ACTIVE_STORAGE_KEY);
}

/**
 * Automatically log out if the user has not opened the webapp for 20 days.
 * Returns true if an existing session was expired and cleared.
 */
export function enforceInactivityTimeout(): boolean {
  if (typeof window === "undefined") return false;
  const hasAuth = Boolean(getStoredSessionToken() || getStoredApiKey());
  if (!hasAuth) return false;

  const rawLast = window.localStorage.getItem(LAST_ACTIVE_STORAGE_KEY);
  if (!rawLast) {
    touchSessionActivity();
    return false;
  }
  const lastActive = Number(rawLast);
  if (!Number.isFinite(lastActive) || Date.now() - lastActive > INACTIVITY_TIMEOUT_MS) {
    clearStoredAuth();
    return true;
  }
  touchSessionActivity();
  return false;
}

export function getActiveAuthToken(): string {
  enforceInactivityTimeout();
  return getStoredSessionToken() || getStoredApiKey();
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...(extra || {}) };
  const sess = getStoredSessionToken();
  const key = getStoredApiKey();
  if (sess) {
    headers["Authorization"] = `Bearer ${sess}`;
  } else if (key) {
    headers["X-API-Key"] = key;
  }
  return headers;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.error?.message) {
        message = `${body.error.code}: ${body.error.message}`;
      }
    } catch {
      // ignore parse failure
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export interface EngineCapabilities {
  engine_version: string;
  engine_name?: string;
  job_types: string[];
  auth_enabled: boolean;
  require_user_api_key?: boolean;
  multi_tenant?: boolean;
  key_prefix?: string;
  default_worker_slots?: number;
  smtp_configured: boolean;
  webhook_signing_enabled: boolean;
}

export interface VerifyKeyResponse {
  valid: boolean;
  user_id: string;
  name: string;
  email: string;
  key_preview: string;
  worker_slots: number;
  workers_active: boolean;
  workers_started_at: string;
}

export interface ApiKeyItem {
  id: string;
  name: string;
  key_preview: string;
  activated_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface ApiKeyCreateResponse extends ApiKeyItem {
  raw_key: string;
  message?: string;
}

export interface AuthMeResponse {
  user_id: string | null;
  name: string;
  email: string | null;
  key_preview: string | null;
  worker_slots: number;
  workers_started_at: string | null;
  active_keys_count: number;
  auth_type: string;
  session_token?: string | null;
}

export interface LoginOtpResponse {
  user_id: string;
  name: string;
  email: string;
  delivery: "smtp" | "dev_console";
  expires_in_minutes: number;
  message: string;
  dev_otp?: string | null;
}

export interface VerifyLoginOtpResponse {
  user_id: string;
  name: string;
  email: string;
  worker_slots: number;
  workers_started_at: string | null;
  session_token: string;
  keys: ApiKeyItem[];
}

export async function fetchCapabilities(): Promise<EngineCapabilities> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/capabilities`, { cache: "no-store" });
  return handleJson<EngineCapabilities>(res);
}

export async function fetchMetrics(): Promise<MetricsSnapshot> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/metrics`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<MetricsSnapshot>(res);
}

export async function fetchJobs(
  status?: string,
  limit = 100,
  search?: string
): Promise<{ items: Job[]; total: number }> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (status && status !== "ALL") {
    params.set("status", status);
  }
  if (search && search.trim()) {
    params.set("search", search.trim());
  }
  const res = await fetch(`${getApiBaseUrl()}/api/v1/jobs?${params.toString()}`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<{ items: Job[]; total: number }>(res);
}

export async function fetchWorkers(): Promise<WorkerInfo[]> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/workers`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<WorkerInfo[]>(res);
}

export async function fetchDlq(): Promise<DeadLetterEntry[]> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/dlq`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<DeadLetterEntry[]>(res);
}

export async function fetchSchedules(): Promise<ScheduleItem[]> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/schedules`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<ScheduleItem[]>(res);
}

export async function submitJob(payload: {
  job_type: string;
  payload: Record<string, unknown>;
  priority: number;
  max_retries: number;
  delay_seconds?: number;
  timeout_sec?: number;
  callback_url?: string;
  idempotency_key?: string;
}): Promise<Job> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/jobs`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  return handleJson<Job>(res);
}

export async function cancelJob(jobId: string): Promise<Job> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/jobs/${jobId}/cancel`, {
    method: "POST",
    headers: authHeaders(),
  });
  return handleJson<Job>(res);
}

export async function createSchedule(payload: {
  name: string;
  cron_expr?: string;
  interval_seconds?: number;
  job_type: string;
  payload: Record<string, unknown>;
  priority: number;
}): Promise<ScheduleItem> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/schedules`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  return handleJson<ScheduleItem>(res);
}

export async function toggleSchedule(scheduleId: string): Promise<ScheduleItem> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/schedules/${scheduleId}/toggle`, {
    method: "PATCH",
    headers: authHeaders(),
  });
  return handleJson<ScheduleItem>(res);
}

export async function deleteSchedule(scheduleId: string): Promise<void> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/schedules/${scheduleId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  return handleJson<void>(res);
}

export async function submitDag(nodes: Array<Record<string, unknown>>): Promise<{
  execution_order: string[];
  nodes: Record<string, Job>;
}> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/dags`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ nodes }),
  });
  return handleJson<{ execution_order: string[]; nodes: Record<string, Job> }>(res);
}

export async function replayDlqJob(id: string): Promise<Job> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/dlq/${id}/replay`, {
    method: "POST",
    headers: authHeaders(),
  });
  return handleJson<Job>(res);
}

export async function deleteDlqEntry(id: string): Promise<void> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/dlq/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  return handleJson<void>(res);
}

export async function verifyApiKey(apiKey: string): Promise<VerifyKeyResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/auth/verify-key`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey.trim() }),
  });
  return handleJson<VerifyKeyResponse>(res);
}

export async function fetchApiKeys(): Promise<ApiKeyItem[]> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/keys`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  return handleJson<ApiKeyItem[]>(res);
}

export async function createApiKey(name: string): Promise<ApiKeyCreateResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/keys`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ name: name.trim() || "Secondary Key" }),
  });
  return handleJson<ApiKeyCreateResponse>(res);
}

export async function revokeApiKey(keyId: string): Promise<ApiKeyItem> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/keys/${keyId}/revoke`, {
    method: "POST",
    headers: authHeaders(),
  });
  return handleJson<ApiKeyItem>(res);
}

export async function fetchAuthMe(): Promise<AuthMeResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  const data = await handleJson<AuthMeResponse>(res);
  if (data.session_token) {
    setStoredSessionToken(data.session_token);
  }
  return data;
}

export async function requestLoginOtp(email: string): Promise<LoginOtpResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/auth/login-otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim() }),
  });
  return handleJson<LoginOtpResponse>(res);
}

export async function verifyLoginOtp(email: string, otp: string): Promise<VerifyLoginOtpResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/v1/auth/verify-login-otp`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim(), otp: otp.trim() }),
  });
  return handleJson<VerifyLoginOtpResponse>(res);
}
