"use client";

import { formatCurrency, formatDateLabel, formatPercent } from "@/lib/format";
import type { OpportunityCard } from "@/lib/types";

type Props = {
  opportunities: OpportunityCard[];
  search: string;
  selectedPreparationId: string | null;
  onSelect: (prepId: string | null) => void;
};

export function OpportunitiesPanel({ opportunities, search, selectedPreparationId, onSelect }: Props) {
  const visible = opportunities.filter((item) => {
    const haystack = [item.title, item.source, item.eligibility, item.essayPrompt, item.description, item.tier]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return !search || haystack.includes(search.toLowerCase());
  });

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>Opportunities</h2>
          <p>High-value scholarship candidates and their preparation state.</p>
        </div>
      </div>

      <div className="list-stack">
        {visible.length === 0 ? (
          <div className="empty-copy">No opportunities match the current filter.</div>
        ) : (
          visible.map((item) => {
            const isSelectable = Boolean(item.prepId);
            const className = `list-card opportunity-card ${selectedPreparationId && item.prepId === selectedPreparationId ? "active" : ""} ${!isSelectable ? "muted-card" : ""}`;

            const body = (
              <>
                <div className="list-card-head">
                  <div>
                    <strong>{item.title}</strong>
                    <div className="meta-line">
                      <span>{item.source}</span>
                      <span>{formatCurrency(item.amount)}</span>
                      <span>{formatDateLabel(item.deadline)}</span>
                    </div>
                  </div>
                  <span className={`badge ${item.prepStatus ?? item.status}`}>{item.prepStatus ?? item.status}</span>
                </div>

                {item.prepBlockerReason ? <p className="list-copy">{item.prepBlockerReason}</p> : null}
                {!isSelectable ? <p className="list-copy">No prep record yet. Use the live source page to inspect this listing.</p> : null}

                <div className="card-footer">
                  <span>Priority {item.priorityScore?.toFixed(1) ?? "—"}</span>
                  <span>Trust {item.trustScore === null ? "—" : formatPercent(item.trustScore)}</span>
                  <span>
                    Fields {item.fieldCompletion.missing}/{item.fieldCompletion.required || item.fieldCompletion.total}
                  </span>
                </div>
              </>
            );

            if (!isSelectable) {
              return (
                <article key={item.id} className={className}>
                  {body}
                  {item.sourceUrl ? (
                    <a className="detail-link inline-link" href={item.sourceUrl} target="_blank" rel="noreferrer">
                      Open source page
                    </a>
                  ) : null}
                </article>
              );
            }

            return (
              <button key={item.id} className={className} onClick={() => onSelect(item.prepId)}>
                {body}
              </button>
            );
          })
        )}
      </div>
    </section>
  );
}
