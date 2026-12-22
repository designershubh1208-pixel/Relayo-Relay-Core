import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Relayo — Relay Core Distributed Task Scheduler & Worker Engine",
  description:
    "Self-hosted, crash-proof distributed job scheduler, DAG workflow engine, and recurring cron worker pool powered by Relay Core, PostgreSQL 16, and Redis 7.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white font-sans text-neutral-950 antialiased selection:bg-primary-100 selection:text-primary-700">
        {children}
      </body>
    </html>
  );
}
