import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Relayo Control Plane — Relay Core Scheduler & Worker Engine",
  description:
    "Observability and orchestration console for Relay Core distributed jobs, DAG pipelines, recurring cron schedules, and dead-letter recovery.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#f7f7f5] font-sans text-[#20292e] antialiased selection:bg-[#e4ebee] selection:text-[#20292e]">
        {children}
      </body>
    </html>
  );
}
