"use client";

import { feedTone } from "@/lib/dashboard";
import { formatRelativeAge } from "@/lib/format";
import type { SystemFeedItem } from "@/lib/types";

type Props = {
  feed: SystemFeedItem[];
};

export function SystemFeed({ feed }: Props) {
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>System feed</h2>
          <p>Recent automation and state changes.</p>
        </div>
      </div>

      <div className="feed-stack">
        {feed.length === 0 ? (
          <div className="empty-copy">No recent system events.</div>
        ) : (
          feed.map((event) => (
            <article key={event.id} className={`feed-item ${feedTone(event.eventType)}`}>
              <div className="feed-item-head">
                <strong>{event.eventType}</strong>
                <span>{formatRelativeAge(event.createdAt)}</span>
              </div>
              <p>{event.message}</p>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
