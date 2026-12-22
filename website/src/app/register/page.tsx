"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, ArrowLeft } from "lucide-react";
import { RegisterPreview } from "@/components/RegisterPreview";
import "./register.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const CONSOLE_URL = process.env.NEXT_PUBLIC_CONSOLE_URL || "http://localhost:3000";

interface RegisterResult {
  user_id: string;
  name: string;
  email: string;
  key_preview?: string | null;
  delivery: "smtp" | "dev_console";
  expires_in_minutes: number;
  message: string;
  dev_otp?: string | null;
}

interface VerifyOtpResult {
  verified: boolean;
  key_preview: string;
  delivery: "smtp" | "dev_console";
  message: string;
  dev_api_key?: string | null;
}

export default function RegisterPage() {
  const [step, setStep] = useState<"register" | "otp" | "done">("register");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [regResult, setRegResult] = useState<RegisterResult | null>(null);
  const [verifyResult, setVerifyResult] = useState<VerifyOtpResult | null>(null);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/api/v1/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim(), email: email.trim() }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = data?.error?.message || data?.detail?.message || "Registration failed";
        throw new Error(msg);
      }
      setRegResult(data as RegisterResult);
      setStep("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach Relay Core API");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/api/v1/auth/verify-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), otp: otp.trim() }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = data?.error?.message || data?.detail?.message || "OTP verification failed";
        throw new Error(msg);
      }
      setVerifyResult(data as VerifyOtpResult);
      setStep("done");
      setTimeout(() => {
        window.location.href = `${CONSOLE_URL}?connect=1`;
      }, 1600);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="register-shell">
      <div className="register-layout">
        <section className="register-main">
          <header className="register-header">
            <Link href="/" className="register-brand">Relayo</Link>
            <div className="register-account-link">
              <span>Already have a verified key?</span>
              <a href={`${CONSOLE_URL}?connect=1`}>Control Plane <ArrowRight size={14} /></a>
            </div>
          </header>
          <div className="register-content">
            <div className="register-content-inner">
              {step === "register" && (
                <form onSubmit={handleRegister} className="space-y-4">
                  <div>
                    <h2 className="font-serif text-2xl font-medium tracking-[-0.03em] text-[#111111]">
                      Create your workspace
                    </h2>
                    <p className="mt-1 text-xs text-[#56636b]">
                      Each verified account gets an isolated queue and 3 dedicated virtual workers.
                    </p>
                  </div>

                  <div className="register-steps" aria-label="Registration progress">
                    <span className="current">Create account</span>
                    <span>Verify email</span>
                  </div>

                  <label className="block text-xs font-semibold text-[#20292e]">
                    Your Name
                    <input
                      type="text"
                      required
                      minLength={2}
                      placeholder="Alex Rivera"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3.5 py-2.5 text-sm text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                    />
                  </label>

                  <label className="block text-xs font-semibold text-[#20292e]">
                    Email Address
                    <input
                      type="email"
                      required
                      placeholder="alex@company.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3.5 py-2.5 text-sm text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                    />
                  </label>

                  {error && (
                    <div className="rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3.5 py-2.5 text-xs text-[#991b1b]">
                      {error}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-full border border-[#111111] bg-[#111111] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
                  >
                    {busy ? "Sending OTP..." : "Send Verification OTP"}
                    <ArrowRight className="h-4 w-4" />
                  </button>

                  <p className="text-center text-xs text-[#56636b]">
                    Already have a verified key?{" "}
                    <a
                      href={`${CONSOLE_URL}?connect=1`}
                      className="font-semibold text-[#385b70] hover:underline"
                    >
                      Open Control Plane &rarr;
                    </a>
                  </p>
                </form>
              )}

              {step === "otp" && regResult && (
                <form onSubmit={handleVerifyOtp} className="space-y-4">
                  <div>
                    <div className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                      Step 2 of 2 · Verify Email
                    </div>
                    <h2 className="mt-1 font-serif text-2xl font-medium tracking-[-0.03em] text-[#111111]">
                      Enter the 6-digit OTP
                    </h2>
                    <p className="mt-1 text-xs leading-relaxed text-[#56636b]">
                      {regResult.message} After verification, we will email your unique{" "}
                      <code className="font-mono font-semibold text-[#111111]">
                        REC-XXXXXXXXXXXX
                      </code>{" "}
                      API key.
                    </p>
                  </div>

                  {regResult.delivery === "dev_console" && regResult.dev_otp && (
                    <div className="rounded-[10px] border border-[#c5d3d9] bg-[#eef3f6] p-4 text-xs text-[#20292e]">
                      <div className="font-bold text-[#294453]">
                        Local Dev Mode (SMTP_HOST not configured)
                      </div>
                      <div className="mt-2 rounded-lg border border-[#cbd3d6] bg-white px-3 py-2">
                        <div className="text-[10px] font-bold uppercase text-[#56636b]">OTP</div>
                        <div className="font-mono text-base font-bold tracking-widest text-[#111111]">
                          {regResult.dev_otp}
                        </div>
                      </div>
                    </div>
                  )}

                  <label className="block text-xs font-semibold text-[#20292e]">
                    6-Digit OTP Code
                    <input
                      type="text"
                      required
                      maxLength={6}
                      minLength={6}
                      inputMode="numeric"
                      placeholder="123456"
                      value={otp}
                      onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
                      className="mt-1.5 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3.5 py-3 text-center font-mono text-2xl font-bold tracking-[0.35em] text-[#111111] focus:border-[#385b70] focus:bg-white focus:outline-none"
                    />
                  </label>

                  {error && (
                    <div className="rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3.5 py-2.5 text-xs text-[#991b1b]">
                      {error}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        setStep("register");
                        setError(null);
                      }}
                      className="rounded-full border border-[#cbd3d6] bg-white px-4 py-2.5 text-xs font-semibold text-[#20292e] hover:bg-[#e9edec]"
                    >
                      Back
                    </button>
                    <button
                      type="submit"
                      disabled={busy || otp.length !== 6}
                      className="inline-flex flex-1 items-center justify-center gap-2 rounded-full border border-[#111111] bg-[#111111] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
                    >
                      {busy ? "Verifying OTP & Sending Key..." : "Verify OTP & Email API Key"}
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>
                </form>
              )}

              {step === "done" && (
                <div className="py-6 text-center">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-[#bddbc9] bg-[#edf6f1] text-[#265c42]">
                    <CheckCircle2 className="h-6 w-6" />
                  </div>
                  <h2 className="mt-4 font-serif text-2xl font-medium text-[#111111]">
                    Email verified! API key sent.
                  </h2>
                  <p className="mt-2 text-xs text-[#56636b]">
                    {verifyResult?.message || `We emailed your REC-... key to ${email}.`}{" "}
                    {verifyResult?.key_preview ? (
                      <>
                        Preview:{" "}
                        <code className="font-mono font-semibold text-[#111111]">
                          {verifyResult.key_preview}
                        </code>
                        .{" "}
                      </>
                    ) : null}
                    Redirecting to the Control Plane—paste the key from your email into the popup
                    and press Enter to start your 3 workers.
                  </p>
                  {verifyResult?.delivery === "dev_console" && verifyResult.dev_api_key && (
                    <div className="mx-auto mt-4 max-w-sm rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3 py-2 text-xs">
                      <div className="text-[10px] font-bold uppercase text-[#56636b]">Dev API Key</div>
                      <div className="font-mono font-bold text-[#385b70] break-all">
                        {verifyResult.dev_api_key}
                      </div>
                    </div>
                  )}
                  <div className="mt-6 flex justify-center gap-3">
                    <a
                      href={`${CONSOLE_URL}?connect=1`}
                      className="inline-flex items-center gap-2 rounded-full border border-[#111111] bg-[#111111] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#38505d]"
                    >
                      Open Dashboard Now <ArrowRight className="h-3.5 w-3.5" />
                    </a>
                    <Link
                      href="/docs#connect-apps"
                      className="inline-flex items-center gap-2 rounded-full border border-[#cbd3d6] bg-white px-5 py-2.5 text-xs font-semibold text-[#20292e] hover:bg-[#e9edec]"
                    >
                      View Integration Docs
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </div>
          <footer className="register-footer"><Link href="/"><ArrowLeft size={14} /> Back to Relayo</Link></footer>
        </section>
        <RegisterPreview />
      </div>
    </main>
  );
}
