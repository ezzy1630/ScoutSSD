"use client";

import { describeSourceActivity, sourceTone } from "@/lib/dashboard";
import { formatCurrency, formatCount, formatRelativeAge } from "@/lib/format";
import type { OverviewData } from "@/lib/types";

type Props = {
  overview: OverviewData | null;
  busySource: string | null;
  onConnectSource: (sourceName: string) => void;
};

export function PipelinePanel({ overview, busySource, onConnectSource }: Props) {
  const pipeline = overview?.pipeline;
  const sources = overview?.sources ?? [];
  const setup = overview?.setup;

  return (
    <section className="panel panel-pipeline">
      <div className="panel-head">
        <div>
          <h2>Pipeline</h2>
          <p>Live system health and progression counts.</p>
        </div>
      </div>

      <div className="pipeline-grid">
        <div className="mini-card">
          <span>Scholarships</span>
          <strong>{formatCount(pipeline?.scholarships ?? 0)}</strong>
        </div>
        <div className="mini-card">
          <span>Potential value</span>
          <strong>{formatCurrency(pipeline?.totalAmount ?? 0)}</strong>
        </div>
        <div className="mini-card">
          <span>Ready</span>
          <strong>{formatCount(pipeline?.readyForReview ?? 0)}</strong>
        </div>
        <div className="mini-card">
          <span>Research ready</span>
          <strong>{formatCount(pipeline?.researchReady ?? 0)}</strong>
        </div>
        <div className="mini-card">
          <span>Approved to submit</span>
          <strong>{formatCount(pipeline?.approvedToSubmit ?? 0)}</strong>
        </div>
      </div>

      <div className="source-strip">
        {sources.map((source) => {
          const authCapable = source.authCapable ?? source.loginRequired;
          const authStatus = source.authStatus === "never_connected" ? "not connected" : source.authStatus;

          return (
            <div key={source.sourceName} className={`source-chip ${sourceTone(source.status)}`}>
              <div className="source-chip-head">
                <strong>{source.sourceName}</strong>
                {authCapable ? <span className={`badge soft ${sourceTone(source.authStatus)}`}>{authStatus}</span> : null}
              </div>
              <span>{describeSourceActivity(source)}</span>
              <small>{source.lastScrapedAt ? `Last scrape ${formatRelativeAge(source.lastScrapedAt)}` : "No successful scrape yet"}</small>
              {authCapable ? (
                <button className="source-action" onClick={() => onConnectSource(source.sourceName)} disabled={busySource === source.sourceName}>
                  {busySource === source.sourceName ? "Opening..." : source.authStatus === "connected" ? "Reconnect" : "Connect source"}
                </button>
              ) : (
                <small>{source.authStatus === "not_required" ? "Public source" : source.authStatus || "No auth status"}</small>
              )}
            </div>
          );
        })}
      </div>

      {setup ? (
        <div className="source-strip">
          <div className="source-chip neutral">
            <div className="source-chip-head">
              <strong>Manual steps</strong>
            </div>
            {setup.authSourcesNeedingConnection.length ? (
              <>
                <span>Sign in the remaining auth-capable platforms.</span>
                <small>
                  If you are already signed into one of these sites in Chrome, close Chrome first, then click <code>Connect source</code> once so ScoutScholar can import that signed-in session snapshot.
                </small>
                {setup.authSourcesNeedingConnection.map((source) => (
                  <small key={source.sourceName}>
                    1. Click <code>Connect source</code> for {source.sourceName}. 2. Finish sign-in in the opened browser. 3. Close the browser window when done.
                    {source.connectUrl ? ` Login page: ${source.connectUrl}` : ""}
                  </small>
                ))}
              </>
            ) : (
              <small>All auth-capable sources are connected.</small>
            )}
            <small>
              Standard docs directory: <code>{setup.documentsDirectory}</code>
            </small>
            <small>
              {setup.documentFiles.length
                ? `Detected docs: ${setup.documentFiles.join(", ")}`
                : "Add resume/transcript PDFs here so upload-capable applications can submit cleanly."}
            </small>
          </div>
        </div>
      ) : null}
    </section>
  );
}
