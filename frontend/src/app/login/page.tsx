"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowRight, MailCheck } from "lucide-react";
import { RegisterPreview } from "@/components/RegisterPreview";
import {
  requestLoginOtp,
  setStoredApiKey,
  setStoredSessionToken,
  verifyLoginOtp,
  type LoginOtpResponse,
} from "@/lib/api";
import "../portal.css";
import "../register/register.css";

export default function LoginPage() {
  const [step, setStep] = useState<"email" | "otp">("email");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsRegister, setNeedsRegister] = useState(false);
  const [otpMeta, setOtpMeta] = useState<LoginOtpResponse | null>(null);

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNeedsRegister(false);
    try {
      const data = await requestLoginOtp(email);
      setOtpMeta(data);
      setStep("otp");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not send login OTP";
      if (msg.includes("USER_NOT_FOUND") || msg.toLowerCase().includes("register")) {
        setNeedsRegister(true);
        setError("No account found for this email. Please register first.");
      } else {
        setError(msg.replace(/^[A-Z_]+:\s*/, ""));
      }
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const data = await verifyLoginOtp(email, otp);
      setStoredSessionToken(data.session_token);
      // Clear any previously stored revoked REC key so dashboard uses the verified session cleanly
      setStoredApiKey("");
      window.location.href = "/dashboard";
    } catch (err) {
      const msg = err instanceof Error ? err.message : "OTP verification failed";
      setError(msg.replace(/^[A-Z_]+:\s*/, ""));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="register-shell">
      <div className="register-layout">
        <section className="register-main">
          <header className="register-header">
            <Link href="/" className="register-brand">
              Relayo
            </Link>
            <div className="register-account-link">
              <span>New to Relayo?</span>
              <Link href="/register">
                Create account <ArrowRight size={14} />
              </Link>
            </div>
          </header>

          <div className="register-content">
            <div className="register-content-inner">
              {step === "email" && (
                <form onSubmit={handleRequestOtp} className="space-y-4">
                  <div>
                    <h2 className="font-serif text-2xl font-medium tracking-[-0.03em] text-[#111111]">
                      Sign in with Email OTP
                    </h2>
                    <p className="mt-1 text-xs text-[#56636b]">
                      Access your Control Plane anytime—even if you revoked your previous API key.
                    </p>
                  </div>

                  <div className="register-steps" aria-label="Login progress">
                    <span className="current">Enter email</span>
                    <span>Verify OTP</span>
                  </div>

                  <label className="block text-xs font-semibold text-[#20292e]">
                    Registered Email Address
                    <input
                      type="email"
                      required
                      autoFocus
                      placeholder="alex@company.com"
                      value={email}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        setNeedsRegister(false);
                      }}
                      className="mt-1.5 w-full rounded-lg border border-[#cbd3d6] bg-[#f8faf9] px-3.5 py-2.5 text-sm text-[#20292e] focus:border-[#385b70] focus:bg-white focus:outline-none"
                    />
                  </label>

                  {error && (
                    <div className="rounded-lg border border-[#f3c2c2] bg-[#fdf0f0] px-3.5 py-2.5 text-xs text-[#991b1b]">
                      <div>{error}</div>
                      {needsRegister && (
                        <div className="mt-2">
                          <Link
                            href="/register"
                            className="inline-flex items-center gap-1 font-bold text-[#111111] underline"
                          >
                            Register new account <ArrowRight className="h-3 w-3" />
                          </Link>
                        </div>
                      )}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-full border border-[#111111] bg-[#111111] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#38505d] disabled:opacity-50"
                  >
                    {busy ? "Checking Email & Sending OTP..." : "Send Login OTP"}
                    <ArrowRight className="h-4 w-4" />
                  </button>

                  <p className="text-center text-xs text-[#56636b]">
                    Have an active REC key?{" "}
                    <Link
                      href="/dashboard?connect=1"
                      className="font-semibold text-[#385b70] hover:underline"
                    >
                      Connect with API key &rarr;
                    </Link>
                  </p>
                </form>
              )}

              {step === "otp" && otpMeta && (
                <form onSubmit={handleVerifyOtp} className="space-y-4">
                  <div>
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.12em] text-[#385b70]">
                      <MailCheck className="h-3.5 w-3.5" />
                      Step 2 of 2 · Verify Login
                    </div>
                    <h2 className="mt-1 font-serif text-2xl font-medium tracking-[-0.03em] text-[#111111]">
                      Enter the 6-digit OTP
                    </h2>
                    <p className="mt-1 text-xs leading-relaxed text-[#56636b]">
                      {otpMeta.message} Once verified, you will enter your Control Plane dashboard
                      and can generate a new API key anytime.
                    </p>
                  </div>

                  {otpMeta.delivery === "dev_console" && otpMeta.dev_otp && (
                    <div className="rounded-[10px] border border-[#c5d3d9] bg-[#eef3f6] p-4 text-xs text-[#20292e]">
                      <div className="font-bold text-[#294453]">
                        Local Dev Mode (SMTP_HOST not configured)
                      </div>
                      <div className="mt-2 rounded-lg border border-[#cbd3d6] bg-white px-3 py-2">
                        <div className="text-[10px] font-bold uppercase text-[#56636b]">
                          Login OTP
                        </div>
                        <div className="font-mono text-base font-bold tracking-widest text-[#111111]">
                          {otpMeta.dev_otp}
                        </div>
                      </div>
                    </div>
                  )}

                  <label className="block text-xs font-semibold text-[#20292e]">
                    6-Digit OTP Code
                    <input
                      type="text"
                      required
                      autoFocus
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
                        setStep("email");
                        setOtp("");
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
                      {busy ? "Verifying OTP..." : "Verify & Open Dashboard"}
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>

          <footer className="register-footer">
            <Link href="/">
              <ArrowLeft size={14} /> Back to Relayo
            </Link>
          </footer>
        </section>
        <RegisterPreview />
      </div>
    </main>
  );
}
