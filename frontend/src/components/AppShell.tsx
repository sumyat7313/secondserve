"use client";

import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  BarChart3,
  CalendarDays,
  CircleHelp,
  Database,
  Gauge,
  Leaf,
  Recycle,
  ShoppingBasket,
  TrendingUp,
} from "lucide-react";

import { getHealth } from "@/lib/api";

export type WorkspacePage =
  | "overview"
  | "forecast"
  | "production"
  | "surplus"
  | "performance"
  | "data";

const NAV = [
  { id: "overview", href: "/", label: "Overview", icon: Gauge },
  { id: "forecast", href: "/forecast", label: "Demand forecast", icon: TrendingUp },
  { id: "production", href: "/production", label: "Production planner", icon: ShoppingBasket },
  { id: "surplus", href: "/surplus", label: "Surplus rescue", icon: Recycle },
  { id: "performance", href: "/performance", label: "Performance", icon: BarChart3 },
] as const;

type Connection = { state: "online" | "offline" | "pending"; label: string };

export function AppShell({
  active,
  crumb,
  workspaceLabel,
  status,
  children,
}: {
  active: WorkspacePage;
  crumb: string;
  workspaceLabel: string;
  status?: Connection;
  children: React.ReactNode;
}) {
  const [live, setLive] = useState<Connection | undefined>(status);

  const statusState = status?.state;
  const statusLabel = status?.label;

  useEffect(() => {
    if (statusState && statusLabel) {
      setLive({ state: statusState, label: statusLabel });
      return;
    }
    let cancelled = false;
    getHealth()
      .then((health) => {
        if (cancelled) return;
        setLive({
          state: health.status === "ok" ? "online" : "offline",
          label: health.supabase_configured ? "Supabase connected" : "API connected",
        });
      })
      .catch(() => {
        if (!cancelled) setLive({ state: "offline", label: "API offline" });
      });
    return () => {
      cancelled = true;
    };
  }, [statusState, statusLabel]);

  const pill = live ?? { state: "pending" as const, label: "Connecting" };

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand-lockup" href="/" aria-label="SecondServe overview">
          <div className="brand-mark"><img src="/logo.jpg" alt="" /></div>
          <div>
            <div className="brand-name">secondserve<span>.</span></div>
            <div className="brand-caption">BAKERY INTELLIGENCE</div>
          </div>
        </a>

        <div className="workspace-switcher">
          <div className="workspace-avatar">DL</div>
          <div className="workspace-copy"><strong>Daily Loaf Bakery</strong><span>Synthetic demo</span></div>
        </div>

        <div className="nav-label">WALK THE DEMO</div>
        <nav className="side-nav" aria-label="Main navigation">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <a key={item.id} className={`nav-item${active === item.id ? " active" : ""}`} href={item.href}>
                <Icon size={17} />
                {item.label}
              </a>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="impact-card">
            <div className="impact-icon"><Leaf size={17} /></div>
            <strong>One loop, four decisions.</strong>
            <p>Forecast the day, bake to the plan, rescue what is left, then measure it.</p>
          </div>
          <a className={`nav-item${active === "data" ? " active" : ""}`} href="/data"><Database size={17} />Data & imports</a>
          <a className="nav-item" href="https://www.nea.gov.sg/our-services/waste-management/waste-statistics-and-overall-recycling" target="_blank" rel="noreferrer"><CircleHelp size={17} />About food waste</a>
          <div className="profile-row"><div className="profile-avatar">D</div><div><strong>Demo operator</strong><span>Bakery manager</span></div></div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><a href="/">Workspace</a><span>/</span><strong>{crumb}</strong></div>
          <div className="topbar-actions">
            <div className={`connection-pill ${pill.state}`}><span className="status-dot" />{pill.label}</div>
            <div className="date-chip"><CalendarDays size={15} />{workspaceLabel}</div>
          </div>
        </header>
        {children}
      </section>
    </main>
  );
}

export function NextStep({
  href,
  step,
  title,
  detail,
}: {
  href: string;
  step: string;
  title: string;
  detail: string;
}) {
  return (
    <a className="next-step" href={href}>
      <span>{step}</span>
      <div>
        <strong>{title}</strong>
        <p>{detail}</p>
      </div>
      <ArrowUpRight size={18} />
    </a>
  );
}
