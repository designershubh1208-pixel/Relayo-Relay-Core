"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowDown, Check, Layers3, ListOrdered, Pause, Play, Radio, Workflow } from "lucide-react";

const chapters = [
  { title: "Submit a job", description: "Your application sends a request with the task details. Relayo accepts the work and returns a job ID so your application can continue.", label: "Request received", icon: Radio, nodes: ["Application", "Relayo API", "Job record"] },
  { title: "Queue the work", description: "The scheduler orders pending jobs by priority and timing. Recurring tasks enter the queue when their schedules are due.", label: "Job queued", icon: ListOrdered, nodes: ["Job record", "Priority queue", "Scheduler"] },
  { title: "Run on a worker", description: "An available worker picks up the job. Dependent tasks wait for their inputs, and interrupted work can be retried.", label: "Worker running", icon: Workflow, nodes: ["Ready queue", "Worker", "Task result"] },
  { title: "Follow the result", description: "See the job move through its states in the Control Plane. Inspect results and review jobs that have exhausted their retries.", label: "Result available", icon: Check, nodes: ["Worker", "Job state", "Control Plane"] },
];

function StoryDiagram({ stage, paused }: { stage: number; paused: boolean }) {
  const svgRef = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const sync = () => {
      if (paused || window.matchMedia("(prefers-reduced-motion: reduce)").matches) svg.pauseAnimations();
      else svg.unpauseAnimations();
    };
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, [paused, stage]);
  const chapter = chapters[stage];
  return (
    <div className={`story-diagram ${paused ? "motion-paused" : ""}`} aria-label={`Illustration of stage ${stage + 1}: ${chapter.title}`}>
      <div className="diagram-bar"><span><Layers3 size={15} /> Execution flow</span><span>0{stage + 1} / 04</span></div>
      <svg ref={svgRef} viewBox="0 0 440 290" className="flow-svg" role="img" aria-label={chapter.nodes.join(" to ")}>
        <defs>
          <pattern id="story-grid" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#dfe5e6" strokeWidth=".8" /></pattern>
        </defs>
        <rect width="440" height="290" fill="url(#story-grid)" />
        <path d="M91 145 H164 Q177 145 177 132 V112 Q177 99 190 99 H250 Q263 99 263 112 V132 Q263 145 276 145 H349" fill="none" stroke="#9aafb8" strokeWidth="2" />
        <path d="M91 145 H164 Q177 145 177 132 V112 Q177 99 190 99 H250 Q263 99 263 112 V132 Q263 145 276 145 H349" fill="none" stroke="#385b70" strokeWidth="2" strokeDasharray="5 7" className="flow-dashes" />
        <circle r="5" fill="#385b70" className="flow-particle">
          <animateMotion dur="2.8s" repeatCount="indefinite" path="M91 145 H164 Q177 145 177 132 V112 Q177 99 190 99 H250 Q263 99 263 112 V132 Q263 145 276 145 H349" />
        </circle>
        {chapter.nodes.map((node, i) => {
          const x = [20, 163, 306][i];
          const y = i === 1 ? 58 : 112;
          return <g key={node}>
            <rect x={x} y={y} width="114" height="66" rx="9" fill={i === 1 ? "#385b70" : "#fff"} stroke={i === 1 ? "#385b70" : "#b4c2c8"} />
            <circle cx={x + 57} cy={y + 18} r="5" fill={i === 1 ? "#d3e1e7" : "#76919e"} />
            <text x={x + 57} y={y + 44} textAnchor="middle" fontSize="12" fontWeight="650" fill={i === 1 ? "#fff" : "#27363d"}>{node}</text>
          </g>;
        })}
      </svg>
      <div className="diagram-status"><span className="diagram-status-dot" />{chapter.label}<span className="diagram-status-end"><Check size={14} /> Stage {stage + 1}</span></div>
    </div>
  );
}

export function ExecutionStory() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const items = useRef<(HTMLElement | null)[]>([]);
  const progress = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const center = window.innerHeight * .46;
      let selected = 0;
      let distance = Infinity;
      items.current.forEach((item, i) => {
        if (!item) return;
        const rect = item.getBoundingClientRect();
        const d = Math.abs(rect.top + rect.height / 2 - center);
        if (d < distance) { distance = d; selected = i; }
      });
      setActive(selected);
      if (progress.current) progress.current.style.width = `${(selected + 1) * 25}%`;
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(update); };
    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <section className="story-section" id="execution">
      <div className="site-wrap">
        <div className="story-intro" data-parallax-parent><div className="eyebrow">THE EXECUTION CYCLE</div><h2 data-parallax="18">Follow a job through Relayo.</h2><p>Scroll through the four stages of a background task.</p></div>
        <div className="story-layout">
          <div className="story-chapters">
            {chapters.map(({ title, description, icon: Icon }, i) => (
              <article key={title} ref={el => { items.current[i] = el; }} className={`story-chapter ${active === i ? "is-active" : ""}`} aria-current={active === i ? "step" : undefined}>
                <div className="chapter-number"><Icon size={17} /> <span>0{i + 1}</span></div>
                <h3>{title}</h3><p>{description}</p>
              </article>
            ))}
          </div>
          <div className="story-visual">
            <StoryDiagram stage={active} paused={paused} />
            <div className="story-progress" aria-hidden="true"><div ref={progress} /></div>
            <div className="story-visual-footer"><button type="button" className="motion-control" onClick={() => setPaused(v => !v)}>{paused ? <Play size={13} /> : <Pause size={13} />}{paused ? "Resume motion" : "Pause motion"}</button><span>0{active + 1} / 04</span></div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function StoryLink() {
  return <a className="story-link" href="#execution">Explore the execution cycle <ArrowDown size={15} /></a>;
}
