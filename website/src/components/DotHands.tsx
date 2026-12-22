"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

const SOURCES = [
  [0, .06, .47, .40], [.53, .06, .47, .40],
  [0, .55, .47, .40], [.53, .55, .47, .40],
];
const LEVELS = [0, .26, .52, .78, 1];
const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const smooth = (a: number, b: number, x: number) => {
  const t = clamp((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};
const hash = (a: number, b: number) => {
  const n = Math.sin(a * 127.1 + b * 311.7) * 43758.5453;
  return n - Math.floor(n);
};
const mixAt = (t: number, on: number, off: number) => smooth(on, on + 1.6, t) * (1 - smooth(off, off + 1.6, t));

export function DotHands() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const elapsed = useRef(0);
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const hero = canvas?.closest<HTMLElement>(".matrix-hero");
    const ctx = canvas?.getContext("2d");
    if (!canvas || !hero || !ctx) return;

    const fields = [document.createElement("canvas"), document.createElement("canvas")];
    const contexts = fields.map(f => f.getContext("2d", { willReadFrequently: true }));
    if (!contexts[0] || !contexts[1]) return;
    const fieldContexts = contexts as CanvasRenderingContext2D[];
    const image = new Image();
    let tiles: HTMLCanvasElement[] = [];
    let width = 0, height = 0, step = 0, rowStep = 0, cols = 0, rows = 0;
    let seeds = new Float32Array(0);
    let quiet = { x: 0, y: 0, rx: 1, ry: 1 };
    let frame = 0, visible = true, lastDraw = -1, start = 0, ready = false;
    let disposed = false;

    const resize = () => {
      const rect = hero.getBoundingClientRect();
      width = rect.width;
      height = rect.height;
      if (!width || !height) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      step = Math.max(5, width / 205);
      rowStep = step * 2.05;
      cols = Math.ceil(width / step);
      rows = Math.ceil(height / rowStep);
      fields.forEach(f => { f.width = cols; f.height = rows; });
      seeds = new Float32Array(cols * rows);
      for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++)
        seeds[j * cols + i] = .55 * hash(i, j) + .45 * hash(j * 3.1, 7.7);
      const copy = hero.querySelector(".matrix-copy")?.getBoundingClientRect();
      if (copy) quiet = {
        x: copy.left - rect.left + copy.width / 2,
        y: copy.top - rect.top + copy.height / 2,
        rx: copy.width / 2 + 18,
        ry: copy.height / 2 + 12,
      };
      if (ready) render(elapsed.current);
    };

    const render = (time: number) => {
      if (!ready || !cols || !rows) return;
      const t = time % 20;
      const a = Math.PI * 2 * t / 20;
      const portrait = height > width;
      const hw = width * (portrait ? .82 : .53);
      const hh = hw * (.40 * 1520) / (.47 * 2688);
      const cy = height * (portrait ? .68 : .54);
      const sx = cols / width, sy = rows / height;

      fieldContexts.forEach((fc, pose) => {
        fc.setTransform(1, 0, 0, 1, 0, 0);
        fc.fillStyle = "#fff";
        fc.fillRect(0, 0, cols, rows);
        fc.imageSmoothingEnabled = true;
        fc.imageSmoothingQuality = "high";
        for (let side = 0; side < 2; side++) {
          const left = side === 0;
          const phase = left ? 0 : Math.PI;
          const reach = (.035 * Math.sin(a + phase) + .012 * Math.sin(2 * a + 1.3 + phase)) * width;
          const scale = 1 + .055 * Math.sin(a + .9 + phase);
          const rot = (left ? 1 : -1) * .04 * Math.sin(a + 2.1 + phase);
          const pivot = left ? 0 : width;
          const x = left ? reach - width * .045 : width - hw + width * .045 - reach;
          fc.save();
          fc.scale(sx, sy);
          fc.translate(pivot, cy);
          fc.rotate(rot);
          fc.scale(scale, scale);
          fc.translate(-pivot, -cy);
          fc.drawImage(tiles[pose * 2 + side], x, cy - hh / 2, hw, hh);
          fc.restore();
        }
      });
      const fieldA = fieldContexts[0].getImageData(0, 0, cols, rows).data;
      const fieldB = fieldContexts[1].getImageData(0, 0, cols, rows).data;
      const mL = mixAt(t, 6.2, 14.6), mR = mixAt(t, 2.4, 10.4);
      const tick = Math.floor(t * 7);
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = "#111";
      const radius = step * .46;
      for (let j = 0; j < rows; j++) {
        const y = (j + .5) * rowStep;
        const shift = hash(j, tick) > .98 ? Math.round((hash(tick, j) - .5) * 6) : 0;
        for (let i = 0; i < cols; i++) {
          const x = (i + .5) * step;
          const seed = seeds[j * cols + i];
          const mix = i < cols / 2 ? mL : mR;
          const sample = (j * cols + clamp(i - shift, 0, cols - 1)) * 4;
          const lum = (seed < mix ? fieldB[sample] : fieldA[sample]) / 255;
          let v = clamp((1 - lum - .16) / .42);
          if (v <= 0) continue;
          if (mix > .001 && mix < .999 && Math.abs(seed - mix) < .12)
            v *= Math.abs(seed - mix) / .12;
          v *= .9 + .1 * Math.sin(t * 2 + seed * 40);
          v *= smooth(.035, .11, Math.abs(x / width - .5));
          const q = Math.hypot((x - quiet.x) / quiet.rx, (y - quiet.y) / quiet.ry);
          v *= smooth(.88, 1.2, q);
          let level = 0;
          for (let k = 1; k < LEVELS.length; k++) if (v >= LEVELS[k] - .13) level = LEVELS[k];
          if (!level) continue;
          const r = radius * (level === .26 ? .38 : level);
          ctx.beginPath();
          ctx.arc(x, y, r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    };

    const animate = (now: number) => {
      frame = 0;
      if (disposed || !ready || !visible || document.hidden || paused || reduced) return;
      if (!start) start = now - elapsed.current * 1000;
      if (lastDraw < 0 || now - lastDraw >= 1000 / 30) {
        elapsed.current = (now - start) / 1000;
        render(elapsed.current);
        lastDraw = now;
      }
      frame = requestAnimationFrame(animate);
    };
    const schedule = () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      start = 0;
      lastDraw = -1;
      if (!ready || !visible || document.hidden) return;
      if (paused || reduced) render(elapsed.current);
      else frame = requestAnimationFrame(animate);
    };
    image.onload = () => {
      if (disposed) return;
      tiles = SOURCES.map(([x, y, w, h]) => {
        const tile = document.createElement("canvas");
        const sw = image.naturalWidth * w, sh = image.naturalHeight * h;
        tile.width = 420;
        tile.height = Math.round(420 * sh / sw);
        const tc = tile.getContext("2d")!;
        tc.imageSmoothingQuality = "high";
        tc.drawImage(image, image.naturalWidth * x, image.naturalHeight * y, sw, sh, 0, 0, tile.width, tile.height);
        return tile;
      });
      ready = true;
      resize();
      schedule();
    };
    image.src = "/images/hands.webp";
    const observer = new ResizeObserver(() => { resize(); if (ready && (paused || reduced)) render(elapsed.current); });
    observer.observe(hero);
    const visibility = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; schedule(); });
    visibility.observe(hero);
    document.addEventListener("visibilitychange", schedule);
    resize();
    return () => {
      disposed = true;
      if (frame) cancelAnimationFrame(frame);
      observer.disconnect();
      visibility.disconnect();
      document.removeEventListener("visibilitychange", schedule);
      image.onload = null;
    };
  }, [paused, reduced]);

  return <>
    <canvas ref={canvasRef} className="dot-hands" aria-hidden="true" />
    {!reduced && <button className="matrix-motion" type="button" onClick={() => setPaused(v => !v)} aria-label={paused ? "Play background motion" : "Pause background motion"}>
      {paused ? <Play size={14} /> : <Pause size={14} />}
      <span>{paused ? "Play motion" : "Pause motion"}</span>
    </button>}
  </>;
}
