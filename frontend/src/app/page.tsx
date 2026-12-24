import Link from "next/link";
import "./portal.css";
import { Activity, ArrowRight, ArrowUpRight, Box as StackBox, Database, Container, CalendarClock, ChevronDown, GitBranch, Layers3, Play, RefreshCw, Workflow, Zap, Box, Clock3, ListChecks } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { AuthAwareCta } from "@/components/AuthAwareCta";
import { InteractiveCodeTabs } from "@/components/InteractiveCodeTabs";
import { ExecutionStory } from "@/components/ExecutionStory";
import { DotHands } from "@/components/DotHands";
import { LandingMotion } from "@/components/LandingMotion";

const features = [
  { icon: Layers3, title: "Priority queues", text: "Keep important work moving with priorities, delayed jobs, and ordered queues." },
  { icon: GitBranch, title: "Workflow orchestration", text: "Connect dependent tasks into multi-step workflows with shared results." },
  { icon: RefreshCw, title: "Automatic recovery", text: "Retry failed jobs and recover work when a worker goes offline." },
  { icon: CalendarClock, title: "Recurring schedules", text: "Run jobs on intervals or cron schedules and manage them from one place." },
  { icon: Activity, title: "Live observability", text: "Follow job states and worker activity in the Control Plane." },
  { icon: ListChecks, title: "Failure replay", text: "Inspect exhausted retries and replay jobs when you are ready." },
];
const cases = [
  { icon: Box, title: "Commerce", text: "Generate invoices and process order tasks in the background." },
  { icon: Workflow, title: "Data pipelines", text: "Chain ingestion, enrichment, and export into a single workflow." },
  { icon: Zap, title: "Notifications", text: "Queue email and webhook delivery with retry handling." },
  { icon: Clock3, title: "Scheduled operations", text: "Run recurring reports and maintenance tasks on a schedule." },
];
const faqs = [
  ["How does my application connect?", "Send an HTTP request to the Relayo API from your application. The integration examples show several ways to get started."],
  ["Do I need Docker?", "Docker Compose starts the services together. You can also run the individual components directly with PostgreSQL and Redis."],
  ["What happens when a worker stops?", "Worker leases expire if heartbeats stop. The scheduler can then requeue interrupted work for another worker."],
];

export default function LandingPage() {
  return (
    <div className="landing">
      <LandingMotion />
      <Navbar active="home" />
      <main>
        <section className="matrix-hero" data-parallax-parent>
          <DotHands />
          <div className="matrix-copy" data-parallax="24">
            <h1><span>From request</span>to result.</h1>
            <p>Schedule, run, and monitor background jobs with Relayo, powered by Relay Core.</p>
            <AuthAwareCta
              className="matrix-cta"
              guestHref="/register"
              guestContent={<>Get your API key <ArrowRight size={16} /></>}
            />
          </div>
          <div className="matrix-stack" data-parallax="12">
            <span className="matrix-stack-label">Built with</span>
            <span><Database size={18} /> PostgreSQL</span>
            <span><StackBox size={18} /> Redis</span>
            <span><Zap size={18} /> FastAPI</span>
            <span><Container size={18} /> Docker</span>
          </div>
        </section>

        <ExecutionStory />

        <section className="light-section" id="why">
          <div className="site-wrap">
            <div className="section-intro" data-reveal>
              <div className="eyebrow section-kicker">THE PLATFORM</div>
              <h2>Background processing, explained.</h2>
              <p>Move slow tasks out of the request path and keep their progress visible from submission to completion.</p>
            </div>
            <div className="benefit-row">
              {[
                { icon: Zap, title: "Responsive applications", text: "Queue reports, emails, and external calls while your app responds immediately." },
                { icon: RefreshCw, title: "Resilient execution", text: "Use retries and worker leases to recover interrupted jobs." },
                { icon: Activity, title: "Clear visibility", text: "Inspect job states and worker activity in the Control Plane." }
              ].map(({icon: Icon, title, text}) => <article className="benefit" key={title}><span className="feature-icon"><Icon size={21} /></span><h3>{title}</h3><p>{text}</p></article>)}
            </div>
          </div>
        </section>

        <section className="features-section light-section" id="features">
          <div className="site-wrap">
            <div className="section-intro split-intro" data-reveal>
              <div><div className="eyebrow section-kicker">CAPABILITIES</div><h2>Scheduling and execution.</h2></div>
              <Link href="/docs#handlers" className="text-link">Explore documentation <ArrowRight size={16} /></Link>
            </div>
            <div className="feature-grid" data-reveal>
              {features.map(({icon: Icon, title, text}) => <article className="feature-card" key={title}><span className="feature-icon"><Icon size={22} /></span><h3>{title}</h3><p>{text}</p></article>)}
            </div>
          </div>
        </section>

        <section className="light-section" id="how-it-works">
          <div className="site-wrap integration-layout">
            <div className="section-intro" data-reveal>
              <div className="eyebrow section-kicker">GETTING STARTED</div>
              <h2>Connect your application.</h2>
              <p>Connect your application over HTTP and let Relayo coordinate the work.</p>
              <div className="steps">
                {[
                  ["Start the stack", "Launch the services with Docker Compose."],
                  ["Submit a job", "Send a task or a workflow to the API."],
                  ["Follow progress", "Inspect results and retries in the Control Plane."]
                ].map(([title, text], i) => <div className="step" key={title}><span>0{i + 1}</span><div><h3>{title}</h3><p>{text}</p></div></div>)}
              </div>
              <Link href="/docs#quickstart" className="text-link">Read the quickstart <ArrowRight size={16} /></Link>
            </div>
            <div className="code-panel"><div className="code-caption"><Play size={15} /> Integration examples</div><InteractiveCodeTabs /></div>
          </div>
        </section>

        <section className="architecture-section">
          <div className="site-wrap">
            <div className="section-intro" data-reveal><div className="eyebrow section-kicker">UNDER THE HOOD</div><h2>One connected stack.</h2><p>Each service in the Relay Core engine has a clear role in the execution lifecycle.</p></div>
            <div className="architecture-grid">
              {[
                ["FastAPI", "Accepts jobs and exposes the API."],
                ["PostgreSQL", "Stores jobs and workflow state."],
                ["Redis", "Coordinates queues and worker leases."],
                ["Workers", "Execute tasks across concurrent slots."],
                ["Control Plane", "Shows job and worker activity."]
              ].map(([name, role]) => <div key={name}><strong>{name}</strong><p>{role}</p></div>)}
            </div>
            <div className="benchmark-strip">
              <div><span className="eyebrow section-kicker">LOCAL BENCHMARK</span><p>Three workers, concurrency 8 each</p></div>
              {[
                ["471.05/s", "API submissions"],
                ["166.56/s", "Job execution"],
                ["17.17 ms", "p50 latency"],
                ["0", "Duplicate claims"]
              ].map(([value, label]) => <div key={label}><strong>{value}</strong><p>{label}</p></div>)}
              <Link className="text-link" href="/docs#benchmarks">Methodology <ArrowRight size={15} /></Link>
            </div>
          </div>
        </section>

        <section className="features-section light-section" id="use-cases">
          <div className="site-wrap">
            <div className="section-intro" data-reveal><div className="eyebrow section-kicker">USE CASES</div><h2>Where Relayo fits.</h2></div>
            <div className="cases-grid" data-reveal>{cases.map(({icon: Icon, title, text}) => <article className="case-card" key={title}><Icon size={22} /><h3>{title}</h3><p>{text}</p></article>)}</div>
          </div>
        </section>
        <section className="light-section">
          <div className="site-wrap faq-wrap">
            <div className="section-intro" data-reveal><div className="eyebrow section-kicker">FAQ</div><h2>Common questions.</h2></div>
            {faqs.map(([q, a]) => <details className="faq-item" key={q}><summary>{q}<ChevronDown size={18} /></summary><p>{a}</p></details>)}
          </div>
        </section>
        <section className="cta-section">
          <div className="site-wrap"><div className="landing-cta"><div><div className="eyebrow hero-eyebrow"><span className="eyebrow-dot" /> RELAYO</div><h2>Ready to run your first job?</h2></div><AuthAwareCta className="action-primary" guestHref="/register" guestContent={<>Register &amp; get REC key <ArrowRight size={17} /></>} /></div></div>
        </section>
      </main>
      <Footer />
    </div>
  );
}

