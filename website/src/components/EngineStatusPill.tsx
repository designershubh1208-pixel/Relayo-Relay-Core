"use client";

import { useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function EngineStatusPill() {
  const [status, setStatus] = useState<"checking" | "online" | "offline">("checking");

  useEffect(() => {
    let active = true;
    fetch(`${API_URL}/health`, { cache: "no-store" })
      .then(res => res.ok ? res.json() : null)
      .then(data => { if (active) setStatus(data?.status === "ok" ? "online" : "offline"); })
      .catch(() => { if (active) setStatus("offline"); });
    return () => { active = false; };
  }, []);

  return (
    <span className={`engine-status engine-status-${status}`} role="status">
      <i /> {status === "online" ? "Relay Core online" : status === "checking" ? "Checking Relay Core" : "Relay Core unavailable"}
    </span>
  );
}
