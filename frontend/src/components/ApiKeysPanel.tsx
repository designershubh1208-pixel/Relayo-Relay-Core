"use client";

import { useState } from "react";
import { Check, Copy, KeyRound, Plus, ShieldOff } from "lucide-react";
import { createApiKey, revokeApiKey, type ApiKeyItem } from "@/lib/api";

export function ApiKeysPanel({
  keys,
  hasTenantKey,
  activeKeyPreview,
  onOpenConnect,
  onChanged,
  onActiveKeyRevoked,
}: {
  keys: ApiKeyItem[];
  hasTenantKey: boolean;
  activeKeyPreview?: string | null;
  onOpenConnect: () => void;
  onChanged: () => void;
  onActiveKeyRevoked?: (keyPreview: string) => void;
}) {
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [newRawKey, setNewRawKey] = useState<string | null>(null);
  const [createMessage, setCreateMessage] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setCreateMessage(null);
    try {
      const created = await createApiKey(label || "App Key");
      setNewRawKey(created.raw_key);
      setCreateMessage(
        created.message || "API key generated. Copy and save it now (shown once)."
      );
      setLabel("");
      setCopied(false);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate key");
    } finally {
      setBusy(false);
    }
  };

  const handleRevoke = async (id: string) => {
    setRevokingId(id);
    setError(null);
    try {
      const revoked = await revokeApiKey(id);
      if (activeKeyPreview && revoked.key_preview === activeKeyPreview && onActiveKeyRevoked) {
        onActiveKeyRevoked(revoked.key_preview);
        return;
      }
      onChanged();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to revoke key";
      if (msg.includes("UNAUTHORIZED") && onActiveKeyRevoked) {
        onActiveKeyRevoked(activeKeyPreview || "current key");
        return;
      }
      setError(msg);
    } finally {
      setRevokingId(null);
    }
  };

  const copyRawKey = async () => {
    if (!newRawKey) return;
    try {
      await navigator.clipboard.writeText(newRawKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Copy failed; please copy the key manually.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-[14px] border border-[#dce1e3] bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg border border-[#dce1e3] bg-[#f5f6f5] p-2 text-[#385b70]">
              <KeyRound className="h-4 w-4" />
            </div>
            <div>
              <h2 className="font-serif text-lg font-medium tracking-[-0.03em] text-[#111111]">
                Relay Core API Keys (REC-XXXXXXXXXXXX)
              </h2>
              <p className="text-xs text-[#56636b]">
                Keys are stored as HMAC-SHA256 hashes. Raw keys are shown once at creation time.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onOpenConnect}
            className="rounded-full border border-[#cbd3d6] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#20292e] transition hover:bg-[#e9edec]"
          >
            Switch / Verify REC Key
          </button>
        </div>

        {!hasTenantKey ? (
          <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] p-6 text-center text-xs text-[#56636b]">
            Connect a verified <code className="font-mono font-semibold text-[#111111]">REC-XXXXXXXXXXXX</code> key
            to generate, inspect, and revoke API keys for your workspace.
            <div className="mt-3">
              <button
                type="button"
                onClick={onOpenConnect}
                className="rounded-full border border-[#111111] bg-[#111111] px-4 py-2 text-xs font-semibold text-white hover:bg-[#38505d]"
              >
                Enter REC API Key
              </button>
            </div>
          </div>
        ) : (
          <>
            <form onSubmit={handleGenerate} className="mb-4 flex flex-wrap gap-2.5">
              <input
                type="text"
                placeholder="Key label (e.g. Production Vercel App)"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                className="min-w-[240px] flex-1 rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3 py-2 text-xs text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
              />
              <button
                type="submit"
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#111111] bg-[#111111] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" /> {busy ? "Generating..." : "Generate REC Key"}
              </button>
            </form>

            {newRawKey && (
              <div className="mb-4 rounded-[10px] border border-[#34424a] bg-[#202b32] p-4 text-xs text-[#e8eef0]">
                {createMessage && (
                  <div className="mb-2.5 rounded-md border border-[#39805f] bg-[#1b3a2c] px-3 py-2 text-[11px] font-medium text-[#d4f2e2]">
                    {createMessage}
                  </div>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-[0.1em] text-[#c5d3d9]">
                    Save your new API key now (shown once)
                  </span>
                  <button
                    type="button"
                    onClick={copyRawKey}
                    className="inline-flex items-center gap-1 rounded-md border border-[#4c5b63] bg-[#29363e] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#3a4a54]"
                  >
                    {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                    {copied ? "Copied" : "Copy key"}
                  </button>
                </div>
                <div className="mt-2 font-mono text-sm font-bold tracking-wide text-white break-all">
                  {newRawKey}
                </div>
              </div>
            )}

            {error && (
              <div className="mb-3 rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3 py-2 text-xs text-[#991b1b]">
                {error}
              </div>
            )}

            {keys.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#cbd3d6] bg-[#f8faf9] py-6 text-center text-xs text-[#56636b]">
                No API keys found for this account.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#dce1e3] text-[10px] font-bold uppercase tracking-[0.12em] text-[#56636b]">
                      <th className="py-2 pr-3">Name</th>
                      <th className="py-2 pr-3">Key Preview</th>
                      <th className="py-2 pr-3">Generated</th>
                      <th className="py-2 pr-3">Last Used</th>
                      <th className="py-2 pr-3">Revoked At</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#dce1e3]">
                    {keys.map((k) => {
                      const isRevoked = Boolean(k.revoked_at);
                      const isCurrent = Boolean(activeKeyPreview && k.key_preview === activeKeyPreview && !isRevoked);
                      return (
                        <tr key={k.id} className="hover:bg-[#f7f7f5]">
                          <td className="py-2.5 pr-3 font-semibold text-[#111111]">
                            {k.name}
                            {isCurrent && (
                              <span className="ml-2 rounded-full border border-[#c5d3d9] bg-[#eef3f6] px-2 py-0.5 text-[10px] font-semibold text-[#294453]">
                                Current
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[#20292e]">{k.key_preview}</td>
                          <td className="py-2.5 pr-3 text-[#56636b]">
                            {new Date(k.created_at).toLocaleString()}
                          </td>
                          <td className="py-2.5 pr-3 text-[#56636b]">
                            {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                          </td>
                          <td className="py-2.5 pr-3 text-[#56636b]">
                            {k.revoked_at ? new Date(k.revoked_at).toLocaleString() : "—"}
                          </td>
                          <td className="py-2.5 pr-3">
                            <span
                              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${
                                isRevoked
                                  ? "border-[#f3c2c2] bg-[#fdf0f0] text-[#991b1b]"
                                  : "border-[#bddbc9] bg-[#edf6f1] text-[#265c42]"
                              }`}
                            >
                              {isRevoked ? "REVOKED" : "ACTIVE"}
                            </span>
                          </td>
                          <td className="py-2.5 text-right">
                            {!isRevoked && (
                              <button
                                type="button"
                                onClick={() => handleRevoke(k.id)}
                                disabled={revokingId === k.id}
                                className="inline-flex items-center gap-1 rounded-md border border-[#f3c2c2] bg-[#fdf0f0] px-2.5 py-1 text-[11px] font-semibold text-[#991b1b] hover:bg-[#fae2e2] disabled:opacity-50"
                              >
                                <ShieldOff className="h-3 w-3" />
                                {revokingId === k.id ? "Revoking..." : "Revoke"}
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
