"use client";

import { formatDateLabel } from "@/lib/format";
import type { BlockerCategory, PreparationCard } from "@/lib/types";

type Props = {
  blocked: PreparationCard[];
  title: string;
  description: string;
  emptyCopy: string;
  search: string;
  selectedPreparationId: string | null;
  onSelect: (prepId: string) => void;
};

function formatBlockerCategory(category: BlockerCategory): string {
  switch (category) {
    case "auth":
      return "Auth";
    case "missing_data":
      return "Missing data";
    case "essay":
      return "Essay";
    case "eligibility":
      return "Eligibility";
    case "verification":
      return "Verification";
    case "manual":
      return "Manual";
    case "closed":
      return "Closed";
    default:
      return "Other";
  }
}

function blockerBadgeTone(category: BlockerCategory): string {
  if (category === "auth") return "warning";
  if (category === "closed") return "danger";
  if (category === "essay" || category === "manual" || category === "verification") return "neutral";
  return "neutral";
}

export function BlockedPanel({ blocked, title, description, emptyCopy, search, selectedPreparationId, onSelect }: Props) {
  const visible = blocked.filter((item) => {
    const haystack = [
      item.title,
      item.source,
      item.blockerReason,
      item.essayPrompt,
      item.blockerCategory,
      item.urlStatus,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return !search || haystack.includes(search.toLowerCase());
  });

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
      </div>

      <div className="list-stack">
        {visible.length === 0 ? (
          <div className="empty-copy">{emptyCopy}</div>
        ) : (
          visible.map((item) => (
            <button
              key={item.id}
              className={`list-card blocked-card ${selectedPreparationId === item.id ? "active" : ""}`}
              onClick={() => onSelect(item.id)}
            >
              <div className="list-card-head">
                <div>
                  <strong>{item.title}</strong>
                  <div className="meta-line">
                    <span>{item.source}</span>
                    <span>{formatDateLabel(item.deadline)}</span>
                    <span className={`badge ${blockerBadgeTone(item.blockerCategory)}`}>{formatBlockerCategory(item.blockerCategory)}</span>
                  </div>
                </div>
                <span className="badge danger">{item.status}</span>
              </div>
              <p>{item.blockerReason || "Needs attention"}</p>
            </button>
          ))
        )}
      </div>
    </section>
  );
}
