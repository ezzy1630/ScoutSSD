"use client";

import { formatCurrency, formatDateLabel } from "@/lib/format";
import type { PreparationCard } from "@/lib/types";

type Props = {
  items: PreparationCard[];
  selectedPreparationId: string | null;
  onSelect: (prepId: string) => void;
  title?: string;
  description?: string;
  emptyCopy?: string;
  actionLabel?: string | null;
  onAction?: (() => void) | null;
  actionDisabled?: boolean;
};

export function ReviewQueuePanel({
  items,
  selectedPreparationId,
  onSelect,
  title = "Ready queue",
  description = "The applications that are closest to review and submit.",
  emptyCopy = "Nothing is ready for review right now.",
  actionLabel = null,
  onAction = null,
  actionDisabled = false,
}: Props) {
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        {actionLabel && onAction ? (
          <button className="action-button primary" onClick={onAction} disabled={actionDisabled || items.length === 0}>
            {actionLabel}
          </button>
        ) : null}
      </div>

      <div className="list-stack">
        {items.length === 0 ? (
          <div className="empty-copy">{emptyCopy}</div>
        ) : (
          items.map((item) => (
            <button
              key={item.id}
              className={`list-card review-card ${selectedPreparationId === item.id ? "active" : ""}`}
              onClick={() => onSelect(item.id)}
            >
              <div className="list-card-head">
                <div>
                  <strong>{item.title}</strong>
                  <div className="meta-line">
                    <span>{item.source}</span>
                    <span>{formatCurrency(item.amount)}</span>
                    <span>{formatDateLabel(item.deadline)}</span>
                  </div>
                </div>
                <span className={`badge ${item.status}`}>{item.status}</span>
              </div>

              <div className="card-footer">
                <span>Priority {item.priorityScore.toFixed(1)}</span>
                <span>Missing {item.missingCount}</span>
                <span>Review flags {item.reviewCount}</span>
              </div>
            </button>
          ))
        )}
      </div>
    </section>
  );
}
