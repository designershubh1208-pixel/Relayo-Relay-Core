"use client";

import Link from "next/link";
import { Children, isValidElement, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, BookOpen, ChevronRight, Search, X } from "lucide-react";
import { DOC_PAGES, pageForHash } from "./doc-pages";

type OutlineItem = { id: string; label: string };

export function DocsWorkspace({ children }: { children: ReactNode }) {
  const [current, setCurrent] = useState<string>(DOC_PAGES[0].id);
  const [outline, setOutline] = useState<OutlineItem[]>([]);
  const [sectionMenu, setSectionMenu] = useState(false);
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [activeAnchor, setActiveAnchor] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const article = useRef<HTMLElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const pages = DOC_PAGES;
  const page = pages.find(p => p.id === current) ?? pages[0];
  const index = pages.findIndex(p => p.id === current);
  const sections = Children.toArray(children).filter(isValidElement);

  useEffect(() => {
    const sync = () => {
      const hash = window.location.hash;
      const next = pageForHash(hash);
      setCurrent(next.id);
      setActiveAnchor(hash.slice(1) || next.id);
      setSectionMenu(false);
      if (hash.slice(1) === next.id) window.scrollTo({ top: 0, behavior: "instant" });
      else if (hash) requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView({ block: "start" }));
    };
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  useEffect(() => {
    const hash = window.location.hash.slice(1);
    if (hash && pageForHash(hash).id === current) {
      if (hash === current) window.scrollTo({ top: 0, behavior: "instant" });
      else document.getElementById(hash)?.scrollIntoView({ block: "start" });
    }
    const section = article.current?.querySelector<HTMLElement>(`#${current}`);
    const items = Array.from(section?.querySelectorAll<HTMLElement>("[data-toc]") ?? []);
    setOutline([{ id: current, label: "Overview" }, ...items.map(el => ({ id: el.id, label: el.dataset.toc || "" }))]);
    const update = () => {
      let id = current;
      for (const el of items) if (el.getBoundingClientRect().top <= 130) id = el.id;
      setActiveAnchor(id);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [current]);

  const openSearch = useCallback(() => {
    setQuery("");
    setSearchOpen(true);
    dialog.current?.showModal();
    requestAnimationFrame(() => searchInput.current?.focus());
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (!dialog.current?.open) openSearch();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openSearch]);

  const closeSearch = () => { dialog.current?.close(); setSearchOpen(false); };
  const results = pages.filter(p => `${p.title} ${p.description} ${p.keywords}`.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <div className="docs-workspace">
      <div className="docs-grid">
        <aside className="docs-sidebar">
          <div className="docs-sidebar-title"><BookOpen size={18} /> Documentation</div>
          <button className="docs-search-trigger" type="button" onClick={openSearch}><Search size={16} /><span>Search docs</span><kbd>⌘ / Ctrl K</kbd></button>
          <button className="docs-mobile-toggle" type="button" aria-expanded={sectionMenu} onClick={() => setSectionMenu(v => !v)}>Sections <span>{page.title} ▾</span></button>
          <nav className={`docs-nav ${sectionMenu ? "docs-nav-open" : ""}`} aria-label="Documentation sections">
            {["Get started", "Guides", "Reference"].map(group => <div className="docs-nav-group" key={group}>
              <div className="docs-nav-label">{group}</div>
              {pages.filter(p => p.group === group).map(p => <a key={p.id} href={`#${p.id}`} aria-current={current === p.id ? "page" : undefined} onClick={() => setSectionMenu(false)}>{p.title}</a>)}
            </div>)}
          </nav>
        </aside>

        <main className="docs-main">
          <div className="docs-breadcrumb"><Link href="/">Relayo</Link><ChevronRight size={14} /><span>Documentation</span><ChevronRight size={14} /><span>{page.group}</span></div>
          <div className="docs-page-header">
            <div className="docs-page-category">{page.group}</div>
            <h1>{page.title}</h1>
            <p>{page.description}</p>
          </div>
          <article className="docs-article" ref={article}>
            {sections.map(section => {
              const element = section as React.ReactElement<{ id?: string }>;
              return <div key={element.props.id} hidden={element.props.id !== current}>{element}</div>;
            })}
          </article>
          <nav className="docs-pagination" aria-label="Adjacent documentation pages">
            {index > 0 ? <a href={`#${pages[index - 1].id}`}><span><ArrowLeft size={15} /> Previous</span><strong>{pages[index - 1].title}</strong></a> : <div />}
            {index < pages.length - 1 && <a className="docs-next" href={`#${pages[index + 1].id}`}><span>Next <ArrowRight size={15} /></span><strong>{pages[index + 1].title}</strong></a>}
          </nav>
        </main>

        <aside className="docs-outline">
          <div className="docs-nav-label">On this page</div>
          <nav aria-label="On this page">
            {outline.map(item => <a key={item.id} href={`#${item.id}`} aria-current={activeAnchor === item.id ? "location" : undefined}>{item.label}</a>)}
          </nav>
          <button type="button" className="docs-back-top" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>Back to top ↑</button>
        </aside>
      </div>

      <dialog ref={dialog} className="docs-search-dialog" onClose={() => setSearchOpen(false)} onClick={e => { if (e.target === e.currentTarget) closeSearch(); }}>
        <div className="docs-search-box">
          <div className="docs-search-input"><Search size={20} /><input ref={searchInput} value={query} onChange={e => setQuery(e.target.value)} placeholder="Search documentation..." aria-label="Search documentation" /><button type="button" onClick={closeSearch} aria-label="Close search"><X size={19} /></button></div>
          <div className="docs-search-results">
            <div className="docs-nav-label">{query ? "Results" : "Browse documentation"}</div>
            {results.length ? results.map(p => <a key={p.id} href={`#${p.id}`} onClick={closeSearch}><span><strong>{p.title}</strong><small>{p.group}</small></span><ChevronRight size={16} /></a>) : <p>No matching pages. Try another search.</p>}
          </div>
          <div className="docs-search-hint">{searchOpen ? "Esc to close" : ""}</div>
        </div>
      </dialog>
    </div>
  );
}
