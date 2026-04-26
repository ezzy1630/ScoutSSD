"use client";

import { useEffect, useState } from "react";
import { formatConfidence, formatCurrency, formatDateLabel, formatPercent, formatRelativeAge } from "@/lib/format";
import type { PreparationDetail, ApplicationFieldCard } from "@/lib/types";

type Props = {
  preparation: PreparationDetail | null;
  busyAction: string | null;
  onSaveField: (field: ApplicationFieldCard, value: string) => Promise<void>;
  onSaveEssay: (content: string) => Promise<void>;
  onApprove: () => Promise<void>;
  onReject: () => Promise<void>;
  onRetry: () => Promise<void>;
  onEmailVerified: () => Promise<void>;
};

export function PreparationDetailView({
  preparation,
  busyAction,
  onSaveField,
  onSaveEssay,
  onApprove,
  onReject,
  onRetry,
  onEmailVerified,
}: Props) {
  const [fieldDrafts, setFieldDrafts] = useState<Record<string, string>>({});
  const [essayDraft, setEssayDraft] = useState("");

  useEffect(() => {
    if (!preparation) return;
    const nextFieldDrafts: Record<string, string> = {};
    preparation.fields.forEach((field) => {
      nextFieldDrafts[field.fieldName] = field.value ?? "";
    });
    setFieldDrafts(nextFieldDrafts);
    setEssayDraft(preparation.essayDraftContent ?? "");
  }, [preparation]);

  if (!preparation) {
    return (
      <section className="panel panel-detail">
        <div className="panel-head">
          <div>
            <h2>Review queue</h2>
            <p>Select an opportunity or blocked item to inspect the live prep record.</p>
          </div>
        </div>
        <div className="empty-copy">Nothing selected yet.</div>
      </section>
    );
  }

  const primaryApplicationUrl = preparation.verifiedLiveUrl;
  const evidenceLinks = [
    { label: "Listing", href: preparation.listingUrl },
    { label: "Detail", href: preparation.detailUrl },
    { label: "Application candidate", href: preparation.applicationUrl },
    { label: "Current page", href: preparation.currentUrl },
    { label: "Source page", href: preparation.sourceUrl },
  ].filter((item) => item.href);

  return (
    <section className="panel panel-detail">
      <div className="panel-head">
        <div>
          <h2>{preparation.title}</h2>
          <p>
            {preparation.source} · {formatCurrency(preparation.amount)} · {formatDateLabel(preparation.deadline)}
          </p>
        </div>
        <div className={`badge ${preparation.status}`}>{preparation.status}</div>
      </div>

      <div className="detail-metrics">
        <div className="metric">
          <span>Priority</span>
          <strong>{preparation.priorityScore.toFixed(1)}</strong>
        </div>
        <div className="metric">
          <span>Field progress</span>
          <strong>{preparation.fieldCount - preparation.missingCount}/{preparation.requiredCount || preparation.fieldCount}</strong>
        </div>
        <div className="metric">
          <span>Confidence</span>
          <strong>{formatPercent(Math.min(1, preparation.priorityScore / 100))}</strong>
        </div>
        <div className="metric">
          <span>Essay status</span>
          <strong>{preparation.essayStatus}</strong>
        </div>
        <div className="metric">
          <span>Approval mode</span>
          <strong>{preparation.approvalMode || "—"}</strong>
        </div>
        <div className="metric">
          <span>URL status</span>
          <strong>{preparation.urlStatus || "unknown"}</strong>
        </div>
      </div>

      <div className="field-table">
        <div className="field-table-head">
          <span>Field</span>
          <span>Value</span>
          <span>Source</span>
          <span>Confidence</span>
          <span />
        </div>

        {preparation.fields.length === 0 ? (
          <div className="empty-copy">No application fields have been captured yet.</div>
        ) : (
          preparation.fields.map((field) => (
            <div key={field.id} className={`field-row ${field.required ? "required" : ""}`}>
              <div className="field-label">
                <strong>{field.label || field.fieldName}</strong>
                <span>{field.required ? "Required" : "Optional"}</span>
              </div>
              <input
                className="field-input"
                value={fieldDrafts[field.fieldName] ?? ""}
                onChange={(event) => setFieldDrafts((current) => ({ ...current, [field.fieldName]: event.target.value }))}
              />
              <div className="field-source">
                <span>{field.sourceType}</span>
                <small>{field.sourceReference || "No provenance"}</small>
              </div>
              <div className="field-confidence">
                <strong>{formatConfidence(field.confidence)}</strong>
                {field.needsReview ? <span className="warning-chip">review</span> : null}
              </div>
              <button
                className="field-save"
                disabled={busyAction === `field:${field.fieldName}`}
                onClick={() => onSaveField(field, fieldDrafts[field.fieldName] ?? "")}
              >
                {busyAction === `field:${field.fieldName}` ? "Saving..." : "Save"}
              </button>
            </div>
          ))
        )}
      </div>

      <div className="essay-panel">
        <div className="essay-head">
          <div>
            <strong>Essay</strong>
            <p>{preparation.essayPrompt || "No essay prompt captured yet."}</p>
          </div>
          <span className="badge soft">{preparation.draftModelUsed || "no draft"}</span>
        </div>

        {preparation.readyExceptFor.length > 0 ? (
          <div className="empty-copy compact">Ready except for: {preparation.readyExceptFor.join(", ")}</div>
        ) : null}

        <textarea
          className="essay-editor"
          value={essayDraft}
          onChange={(event) => setEssayDraft(event.target.value)}
          rows={14}
          placeholder="Essay draft will appear here."
        />

        <div className="essay-actions">
          <button className="action-button primary" onClick={() => onSaveEssay(essayDraft)} disabled={busyAction === "essay"}>
            {busyAction === "essay" ? "Saving..." : "Save essay"}
          </button>
          <button className="action-button" onClick={onApprove} disabled={busyAction === "approve"}>
            {busyAction === "approve" ? "Approving..." : "Approve"}
          </button>
          <button className="action-button" onClick={onRetry} disabled={busyAction === "retry"}>
            {busyAction === "retry" ? "Retrying..." : "Retry"}
          </button>
          <button className="action-button" onClick={onReject} disabled={busyAction === "reject"}>
            {busyAction === "reject" ? "Rejecting..." : "Reject"}
          </button>
          <button className="action-button" onClick={onEmailVerified} disabled={busyAction === "mark_email_verified"}>
            {busyAction === "mark_email_verified" ? "Updating..." : "Email verified"}
          </button>
        </div>
      </div>

      <div className="activity-grid">
        <section className="activity-panel">
          <div className="activity-head">
            <strong>Automation trail</strong>
            <span>{preparation.reviewEvents.length} events</span>
          </div>
          <div className="activity-stack">
            {preparation.reviewEvents.length === 0 ? (
              <div className="empty-copy compact">No review events recorded yet.</div>
            ) : (
              preparation.reviewEvents.slice(0, 6).map((event) => (
                <article key={event.id} className="activity-item">
                  <div className="feed-item-head">
                    <strong>{event.eventType}</strong>
                    <span>{formatRelativeAge(event.createdAt)}</span>
                  </div>
                  <p>{event.comment || `${event.actor} updated this preparation.`}</p>
                </article>
              ))
            )}
          </div>
        </section>

        <section className="activity-panel">
          <div className="activity-head">
            <strong>Browser runs</strong>
            <span>{preparation.browserRuns.length} sessions</span>
          </div>
          <div className="activity-stack">
            {preparation.browserRuns.length === 0 ? (
              <div className="empty-copy compact">No browser session has been recorded for this preparation yet.</div>
            ) : (
              preparation.browserRuns.slice(0, 4).map((run) => (
                <article key={run.id} className="activity-item">
                  <div className="feed-item-head">
                    <strong>{run.source}</strong>
                    <span>{run.updatedAt ? formatRelativeAge(run.updatedAt) : formatRelativeAge(run.createdAt)}</span>
                  </div>
                  <p>{run.lastAction || run.status}</p>
                  {run.lastUrl ? (
                    <a className="detail-link inline-link" href={run.lastUrl} target="_blank" rel="noreferrer">
                      Open last page
                    </a>
                  ) : null}
                </article>
              ))
            )}
          </div>
        </section>
      </div>

      <div className="detail-foot">
        <div>
          <span>Verified application target</span>
          {primaryApplicationUrl ? (
            <a className="detail-link" href={primaryApplicationUrl} target="_blank" rel="noreferrer">
              Open verified application
            </a>
          ) : (
            <strong>—</strong>
          )}
        </div>
        <div>
          <span>Blocker</span>
          <strong>{preparation.blockerReason || "None"}</strong>
        </div>
        <div>
          <span>Last event</span>
          <strong>{preparation.lastEventAt ? formatRelativeAge(preparation.lastEventAt) : "—"}</strong>
        </div>
        <div>
          <span>Draft word count</span>
          <strong>{preparation.draftWordCount ?? 0}</strong>
        </div>
      </div>

      <details className="activity-panel">
        <summary className="activity-head">
          <strong>Evidence and source links</strong>
          <span>{evidenceLinks.length} links</span>
        </summary>
        <div className="activity-stack">
          {evidenceLinks.length === 0 ? (
            <div className="empty-copy compact">No secondary links recorded.</div>
          ) : (
            evidenceLinks.map((item) => (
              <article key={`${item.label}:${item.href}`} className="activity-item">
                <div className="feed-item-head">
                  <strong>{item.label}</strong>
                </div>
                <a className="detail-link inline-link" href={item.href ?? undefined} target="_blank" rel="noreferrer">
                  Open {item.label.toLowerCase()}
                </a>
              </article>
            ))
          )}
        </div>
      </details>
    </section>
  );
}
