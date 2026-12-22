"use client";

import { useEffect, useState } from "react";
import Lenis from "lenis";

export function LandingMotion() {
  const [intro, setIntro] = useState(true);

  useEffect(() => {
    const timer = window.setTimeout(() => setIntro(false), 1350);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const root = document.querySelector<HTMLElement>(".landing");
    if (!root) return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let cleanup = () => {};

    const setup = () => {
      cleanup();
      if (media.matches) return;
      const lenis = new Lenis({ lerp: .085, smoothWheel: true, anchors: true });
      let frame = 0;
      let dirty = true;
      const layers = Array.from(root.querySelectorAll<HTMLElement>("[data-parallax]"));
      const markDirty = () => { dirty = true; };
      const reveal = new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            reveal.unobserve(entry.target);
          }
        });
      }, { threshold: .1 });
      root.querySelectorAll<HTMLElement>("[data-reveal]").forEach(el => reveal.observe(el));
      root.classList.add("motion-ready");

      const tick = (time: number) => {
        lenis.raf(time);
        if (dirty) {
          dirty = false;
          const height = window.innerHeight;
          const positions = layers.map(el => {
            const parent = el.closest<HTMLElement>("[data-parallax-parent]") ?? el.parentElement;
            const rect = parent?.getBoundingClientRect();
            if (!rect) return 0;
            const distance = (height / 2 - (rect.top + rect.height / 2)) / height;
            const amount = Number(el.dataset.parallax) || 0;
            return Math.max(-1, Math.min(1, distance)) * amount;
          });
          layers.forEach((el, i) => el.style.setProperty("--parallax-y", `${positions[i].toFixed(2)}px`));
        }
        frame = requestAnimationFrame(tick);
      };
      lenis.on("scroll", markDirty);
      window.addEventListener("resize", markDirty);
      frame = requestAnimationFrame(tick);
      cleanup = () => {
        cancelAnimationFrame(frame);
        lenis.destroy();
        reveal.disconnect();
        window.removeEventListener("resize", markDirty);
        root.classList.remove("motion-ready");
        layers.forEach(el => el.style.removeProperty("--parallax-y"));
        cleanup = () => {};
      };
    };
    setup();
    media.addEventListener("change", setup);
    return () => { cleanup(); media.removeEventListener("change", setup); };
  }, []);

  return intro ? <div className="site-intro" aria-hidden="true"><span>Relayo<span className="intro-period">.</span></span></div> : null;
}
