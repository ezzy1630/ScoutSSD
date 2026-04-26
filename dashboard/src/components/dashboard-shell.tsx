"use client";

import type { ReactNode } from "react";
import { buildAutomationSummary } from "@/lib/dashboard";
import { formatRelativeAge } from "@/lib/format";
import type { OverviewData } from "@/lib/types";

type Props = {
  overview: OverviewData | null;
  lastUpdated: string | null;
  refreshing: boolean;
  search: string;
  statusMessage: string | null;
  busyControl: string | null;
  onSearchChange: (value: string) => void;
  onRefresh: () => void;
  onRunSupervisor: () => void;
  onRefreshKnowledge: () => void;
  children: ReactNode;
};

export function DashboardShell({
  overview,
  lastUpdated,
  refreshing,
  search,
  statusMessage,
  busyControl,
  onSearchChange,
  onRefresh,
  onRunSupervisor,
  onRefreshKnowledge,
  children,
}: Props) {
  const automationSummary = buildAutomationSummary(overview, lastUpdated ?? undefined);

  return (
    <div className="dashboard-shell">
      <div className="ambient ambient-a" />
      <div className="ambient ambient-b" />

      <header className="hero">
        <div>
          <div className="eyebrow">ScoutScholar control plane</div>
          <h1>Autonomous scholarship review system</h1>
          <p>
            Continuous discovery, qualification, grounded drafting, and human-gated submission prep.
          </p>
        </div>

        <div className="hero-controls">
          <label className="search-box">
            <span>Search</span>
            <input
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Scholarships, sources, blockers, fields..."
            />
          </label>

          <button className="refresh-button" onClick={onRefresh} disabled={refreshing}>
            {refreshing ? "Refreshing..." : "Refresh now"}
          </button>

          <div className="control-row">
            <button className="action-button primary" onClick={onRunSupervisor} disabled={busyControl === "run_supervisor_tick"}>
              {busyControl === "run_supervisor_tick" ? "Running..." : "Run supervisor"}
            </button>
            <button className="action-button" onClick={onRefreshKnowledge} disabled={busyControl === "refresh_knowledge"}>
              {busyControl === "refresh_knowledge" ? "Refreshing..." : "Refresh knowledge"}
            </button>
          </div>

          <div className="status-chip">
            <span className="pulse" />
            Live
          </div>
        </div>
      </header>

      <section className="hero-strip">
        <div className="hero-stat">
          <span>Last updated</span>
          <strong>{lastUpdated ? formatRelativeAge(lastUpdated) : "waiting"}</strong>
        </div>
        <div className="hero-stat">
          <span>Active opportunities</span>
          <strong>{overview?.totals.opportunities ?? 0}</strong>
        </div>
        <div className="hero-stat">
          <span>Ready for review</span>
          <strong>{overview?.totals.readyForReview ?? 0}</strong>
        </div>
        <div className="hero-stat">
          <span>Research ready</span>
          <strong>{overview?.totals.researchReady ?? 0}</strong>
        </div>
        <div className="hero-stat">
          <span>Blocked</span>
          <strong>{overview?.totals.blocked ?? 0}</strong>
        </div>
      </section>

      <section className="automation-banner">
        <div>
          <span className="automation-label">Automation status</span>
          <strong>{automationSummary.headline}</strong>
        </div>
        <p>{automationSummary.detail}</p>
      </section>

      {statusMessage ? <section className="status-banner">{statusMessage}</section> : null}

      {children}
    </div>
  );
}
