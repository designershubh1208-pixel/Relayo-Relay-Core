"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ArrowRight } from "lucide-react";
import { enforceInactivityTimeout, getActiveAuthToken } from "@/lib/api";

const CONSOLE_URL = process.env.NEXT_PUBLIC_CONSOLE_URL || "/dashboard";

export function AuthAwareCta({
  className,
  guestHref = "/register",
  guestContent,
  loggedInLabel = "Open Dashboard",
}: {
  className: string;
  guestHref?: string;
  guestContent: ReactNode;
  loggedInLabel?: string;
}) {
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    enforceInactivityTimeout();
    setLoggedIn(Boolean(getActiveAuthToken()));
  }, []);

  if (loggedIn) {
    return (
      <Link className={className} href={CONSOLE_URL}>
        {loggedInLabel} <ArrowRight size={16} />
      </Link>
    );
  }

  return (
    <Link className={className} href={guestHref}>
      {guestContent}
    </Link>
  );
}
