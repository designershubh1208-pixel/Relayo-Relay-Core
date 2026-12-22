"use client";

import {
  Activity,
  ArrowUpRight,
  CalendarClock,
  GitBranch,
  KeyRound,
  Layers,
  Lock,
  Mail,
  Server,
  ShieldCheck,
  Skull,
  Unlock,
  X,
} from "lucide-react";
import type { EngineCapabilities, VerifyKeyResponse } from "@/lib/api";

export type NavTab = "overview" | "jobs" | "dags" | "schedules" | "workers" | "dlq" | "keys";

const PORTAL_URL = process.env.NEXT_PUBLIC_PORTAL_URL || "http://localhost:3001";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  counts: {
    activeJobs: number;
    dagNodes: number;
    schedules: number;
    workers: number;
    dlq: number;
    keys?: number;
  };
  capabilities: EngineCapabilities | null;
  connectedUser?: VerifyKeyResponse | null;
  onDisconnect?: () => void;
}

export function Sidebar({
  activeTab,
  onSelectTab,
  mobileOpen,
  onCloseMobile,
  counts,
  capabilities,
  connectedUser,
  onDisconnect,
}: SidebarProps) {
  const navItems: Array<{
    id: NavTab;
    label: string;
    icon: typeof Activity;
    badge?: number;
    badgeTone?: "rose" | "accent" | "neutral";
  }> = [
    { id: "overview", label: "Overview", icon: Activity },
    { id: "jobs", label: "Jobs Ledger", icon: Layers, badge: counts.activeJobs, badgeTone: "accent" },
    { id: "dags", label: "DAG Pipelines", icon: GitBranch, badge: counts.dagNodes, badgeTone: "neutral" },
    { id: "schedules", label: "Schedules", icon: CalendarClock, badge: counts.schedules, badgeTone: "neutral" },
    { id: "workers", label: "Workers", icon: Server, badge: counts.workers, badgeTone: "neutral" },
    {
      id: "dlq",
      label: "Dead-Letter Queue",
      icon: Skull,
      badge: counts.dlq,
      badgeTone: counts.dlq > 0 ? "rose" : "neutral",
    },
    {
      id: "keys",
      label: "API Keys",
      icon: KeyRound,
      badge: counts.keys,
      badgeTone: "neutral",
    },
  ];

  const badgeClass = (tone: "rose" | "accent" | "neutral" = "neutral") => {
    if (tone === "rose") return "bg-[#fef2f2] text-[#991b1b] border-[#fecaca]";
    if (tone === "accent") return "bg-[#e4ebee] text-[#294453] border-[#c5d3d9]";
    return "bg-[#f5f6f5] text-[#56636b] border-[#dce1e3]";
  };

  const content = (
    <div className="flex h-full flex-col justify-between bg-white text-[#20292e]">
      <div>
        <div className="flex h-16 items-center justify-between border-b border-[#dce1e3] px-5">
          <div>
            <div className="text-[22px] font-bold tracking-[-0.06em] text-[#111111]">Relayo</div>
            <div className="text-[11px] font-medium text-[#56636b]">
              Relay Core {capabilities?.engine_version ? `v${capabilities.engine_version}` : ""}
            </div>
          </div>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1 text-[#56636b] hover:bg-[#f5f6f5] lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-3 py-5">
          <div className="mb-2.5 px-2.5 text-[10px] font-bold uppercase tracking-[0.14em] text-[#385b70]">
            Orchestration
          </div>
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onSelectTab(item.id);
                    onCloseMobile();
                  }}
                  className={`flex w-full items-center justify-between rounded-full px-3.5 py-2 text-[13px] font-semibold transition ${
                    isActive
                      ? "bg-[#f5f6f5] text-[#111111] ring-1 ring-inset ring-[#cbd3d6]"
                      : "text-[#56636b] hover:bg-[#f7f7f5] hover:text-[#20292e]"
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className={`h-4 w-4 ${isActive ? "text-[#385b70]" : "text-[#688695]"}`} />
                    {item.label}
                  </span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold tabular-nums ${badgeClass(
                        item.badgeTone
                      )}`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          <div className="mt-6 space-y-1 border-t border-[#dce1e3] pt-4">
            <a
              href={PORTAL_URL}
              target="_blank"
              rel="noreferrer"
              className="flex items-center justify-between rounded-full px-3.5 py-2 text-[12px] font-semibold text-[#56636b] transition hover:bg-[#f7f7f5] hover:text-[#111111]"
            >
              <span>Portal &amp; Docs</span>
              <ArrowUpRight className="h-3.5 w-3.5 text-[#385b70]" />
            </a>
            <a
              href={`${PORTAL_URL}/register`}
              target="_blank"
              rel="noreferrer"
              className="flex items-center justify-between rounded-full px-3.5 py-2 text-[12px] font-semibold text-[#385b70] transition hover:bg-[#f7f7f5] hover:text-[#111111]"
            >
              <span>Register New Key</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </a>
          </div>
        </div>
      </div>

      <div className="space-y-3 border-t border-[#dce1e3] p-4">
        {connectedUser && (
          <div className="rounded-[12px] border border-[#bddbc9] bg-[#edf6f1] px-3.5 py-2.5 text-[11px]">
            <div className="flex items-center justify-between gap-2">
              <div className="truncate font-bold text-[#265c42]">{connectedUser.name}</div>
              {onDisconnect && (
                <button
                  type="button"
                  onClick={onDisconnect}
                  className="text-[10px] font-semibold text-[#265c42] underline hover:text-[#111111]"
                >
                  Switch
                </button>
              )}
            </div>
            <div className="truncate text-[#265c42]/80">{connectedUser.email}</div>
            <div className="mt-1 font-mono text-[10px] font-semibold text-[#265c42]">
              {connectedUser.key_preview} · {connectedUser.worker_slots} workers
            </div>
          </div>
        )}
        <div className="rounded-[12px] border border-[#dce1e3] bg-[#f8faf9] p-3.5 text-[11px]">
          <div className="mb-2.5 text-[10px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
            Relay Core Runtime
          </div>
          <div className="space-y-2 text-[#56636b]">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                {capabilities?.auth_enabled ? (
                  <Lock className="h-3 w-3 text-[#39805f]" />
                ) : (
                  <Unlock className="h-3 w-3 text-[#688695]" />
                )}
                API Auth
              </span>
              <span className={capabilities?.auth_enabled ? "font-semibold text-[#39805f]" : "text-[#56636b]"}>
                {capabilities?.auth_enabled ? "Enforced" : "Open"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <ShieldCheck className="h-3 w-3 text-[#688695]" />
                HMAC Signing
              </span>
              <span
                className={
                  capabilities?.webhook_signing_enabled ? "font-semibold text-[#39805f]" : "text-[#56636b]"
                }
              >
                {capabilities?.webhook_signing_enabled ? "Active" : "Unset"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <Mail className="h-3 w-3 text-[#688695]" />
                SMTP Mailer
              </span>
              <span className={capabilities?.smtp_configured ? "font-semibold text-[#39805f]" : "text-[#56636b]"}>
                {capabilities?.smtp_configured ? "Ready" : "Unset"}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-64 shrink-0 border-r border-[#dce1e3] bg-white lg:block">{content}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#20292e]/40 backdrop-blur-sm" onClick={onCloseMobile} />
          <aside className="relative z-10 w-64 border-r border-[#dce1e3] bg-white">{content}</aside>
        </div>
      )}
    </>
  );
}
