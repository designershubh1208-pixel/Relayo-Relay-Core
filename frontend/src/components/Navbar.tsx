"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Menu, X } from "lucide-react";
import { enforceInactivityTimeout, getActiveAuthToken } from "@/lib/api";

const CONSOLE_URL = process.env.NEXT_PUBLIC_CONSOLE_URL || "/dashboard";
const links = [
  ["Platform", "/#execution"],
  ["Features", "/#features"],
  ["Integration", "/#how-it-works"],
  ["Docs", "/docs"],
];

export function Navbar({ active = "home" }: { active?: "home" | "docs" }) {
  const [open, setOpen] = useState(false);
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    enforceInactivityTimeout();
    setLoggedIn(Boolean(getActiveAuthToken()));
  }, []);

  return (
    <header className="site-header">
      <div className="site-wrap nav-inner">
        <Link href="/" className="nav-brand" onClick={() => setOpen(false)}><span>Relayo</span></Link>
        <nav className="desktop-nav" aria-label="Main navigation">
          {links.map(([label, href]) => <Link key={href} href={href} aria-current={active === "docs" && href === "/docs" ? "page" : undefined}>{label}</Link>)}
        </nav>
        <div className="nav-actions">
          {loggedIn ? (
            <Link className="nav-start" href={CONSOLE_URL}>
              Dashboard <ArrowUpRight size={15} />
            </Link>
          ) : (
            <>
              <Link className="nav-console" href="/login">Login</Link>
              <Link className="nav-start" href="/register">Get API Key <ArrowUpRight size={15} /></Link>
            </>
          )}
        </div>
        <button className="menu-toggle" type="button" aria-label="Toggle navigation" aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen(!open)}>{open ? <X size={21} /> : <Menu size={21} />}</button>
      </div>
      {open && <nav id="mobile-nav" className="mobile-nav site-wrap" aria-label="Mobile navigation">
        {links.map(([label, href]) => <Link key={href} href={href} onClick={() => setOpen(false)}>{label}</Link>)}
        {loggedIn ? (
          <Link className="nav-start" href={CONSOLE_URL} onClick={() => setOpen(false)}>
            Dashboard <ArrowUpRight size={15} />
          </Link>
        ) : (
          <>
            <Link href="/login" onClick={() => setOpen(false)}>Login</Link>
            <Link className="nav-start" href="/register" onClick={() => setOpen(false)}>Get API Key</Link>
          </>
        )}
      </nav>}
      <div className="reading-progress" aria-hidden="true" />
    </header>
  );
}
