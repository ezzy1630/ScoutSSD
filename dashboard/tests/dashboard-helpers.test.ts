import { describe, expect, it } from "vitest";
import { buildAutomationSummary, describeSourceActivity, feedTone, pickPrimaryPreparationId, sourceTone } from "@/lib/dashboard";
import type { OverviewData } from "@/lib/types";

function buildOverview(partial: Partial<OverviewData> = {}): OverviewData {
  return {
    totals: {
      scholarships: 0,
      opportunities: 0,
      readyForReview: 0,
      researchReady: 0,
      blocked: 0,
      approvedToSubmit: 0,
      submitted: 0,
      totalAmount: 0,
      systemEvents: 0,
    },
    pipeline: {
      scholarships: 0,
      opportunities: 0,
      readyForReview: 0,
      researchReady: 0,
      blocked: 0,
      approvedToSubmit: 0,
      submitted: 0,
      totalAmount: 0,
      systemEvents: 0,
    },
    statusBreakdown: [],
    opportunities: [],
    reviewQueue: [],
    batchQueue: [],
    researchQueue: [],
    authBlockedQueue: [],
    blockedQueue: [],
    sources: [],
    setup: {
      documentsDirectory: "/Volumes/Neural/ScoutSSD/data/application-docs",
      documentFiles: [],
      authSourcesNeedingConnection: [],
    },
    feed: [],
    ...partial,
  };
}

describe("dashboard helpers", () => {
  it("classifies source status tones", () => {
    expect(sourceTone("ok")).toBe("success");
    expect(sourceTone("error")).toBe("danger");
    expect(sourceTone("connected")).toBe("success");
    expect(sourceTone("never_connected")).toBe("warning");
    expect(sourceTone("reauth_required")).toBe("warning");
  });

  it("builds readable source activity labels", () => {
    expect(describeSourceActivity({ itemsFound: 12, newItems: 3 })).toBe("3 new / 12 found");
    expect(describeSourceActivity({ itemsFound: 0, newItems: 0 })).toBe("No new items");
  });

  it("maps system events to meaningful feed tones", () => {
    expect(feedTone("preparation_updated")).toBe("success");
    expect(feedTone("preview_failed")).toBe("warning");
    expect(feedTone("supervisor_error")).toBe("danger");
  });

  it("picks the first review item before falling back to blocked work", () => {
    const reviewFirst = buildOverview({
      reviewQueue: [{ id: "prep-ready-1" } as OverviewData["reviewQueue"][number]],
      blockedQueue: [{ id: "prep-blocked-1" } as OverviewData["blockedQueue"][number]],
    });
    const blockedOnly = buildOverview({
      blockedQueue: [{ id: "prep-blocked-1" } as OverviewData["blockedQueue"][number]],
    });

    expect(pickPrimaryPreparationId(reviewFirst)).toBe("prep-ready-1");
    expect(pickPrimaryPreparationId(blockedOnly)).toBe("prep-blocked-1");
    expect(pickPrimaryPreparationId(buildOverview())).toBeNull();
  });

  it("summarizes active discovery when sources are finding new work", () => {
    const summary = buildAutomationSummary(
      buildOverview({
        totals: {
          scholarships: 13,
          opportunities: 13,
          readyForReview: 4,
          blocked: 1,
          approvedToSubmit: 0,
          submitted: 0,
          totalAmount: 61500,
          systemEvents: 10,
        },
        sources: [
          { sourceName: "fastweb", lastScrapedAt: "2026-03-27T22:00:00.000Z", itemsFound: 5, newItems: 2, status: "ok", errorMessage: null, loginRequired: true, authCapable: true, authStatus: "connected", connectedAt: "2026-03-27T21:59:00.000Z", lastVerifiedAt: "2026-03-27T22:00:00.000Z", lastError: null },
          { sourceName: "bold_org", lastScrapedAt: "2026-03-27T22:05:00.000Z", itemsFound: 1, newItems: 1, status: "ok", errorMessage: null, loginRequired: false, authCapable: true, authStatus: "never_connected", connectedAt: null, lastVerifiedAt: null, lastError: null },
        ],
        feed: [{ id: "evt-1", eventType: "discovery_run", message: "Found 3 new items", createdAt: "2026-03-27T22:06:00.000Z", metadata: {} }],
      }),
      "2026-03-27T22:10:00.000Z",
    );

    expect(summary.headline).toContain("3 new scholarships");
    expect(summary.detail).toContain("2 active sources");
    expect(summary.detail).toContain("4 ready");
  });

  it("summarizes idle discovery when no new scholarships were found", () => {
    const summary = buildAutomationSummary(
      buildOverview({
        totals: {
          scholarships: 13,
          opportunities: 13,
          readyForReview: 10,
          blocked: 3,
          approvedToSubmit: 0,
          submitted: 0,
          totalAmount: 61500,
          systemEvents: 10,
        },
        sources: [
          { sourceName: "fastweb", lastScrapedAt: "2026-03-27T22:00:00.000Z", itemsFound: 0, newItems: 0, status: "ok", errorMessage: null, loginRequired: true, authCapable: true, authStatus: "connected", connectedAt: "2026-03-27T21:59:00.000Z", lastVerifiedAt: "2026-03-27T22:00:00.000Z", lastError: null },
          { sourceName: "bold_org", lastScrapedAt: "2026-03-27T22:05:00.000Z", itemsFound: 0, newItems: 0, status: "ok", errorMessage: null, loginRequired: false, authCapable: true, authStatus: "never_connected", connectedAt: null, lastVerifiedAt: null, lastError: null },
        ],
        feed: [{ id: "evt-1", eventType: "preparation_updated", message: "Prepared 2 items", createdAt: "2026-03-27T22:06:00.000Z", metadata: {} }],
      }),
      "2026-03-27T22:10:00.000Z",
    );

    expect(summary.headline).toContain("No new scholarships");
    expect(summary.detail).toContain("10 ready");
    expect(summary.detail).toContain("3 blocked");
  });

  it("reports auth-needed sources without pausing the whole system", () => {
    const summary = buildAutomationSummary(
      buildOverview({
        sources: [
          { sourceName: "fastweb", lastScrapedAt: null, itemsFound: 0, newItems: 0, status: "idle", errorMessage: null, loginRequired: true, authCapable: true, authStatus: "never_connected", connectedAt: null, lastVerifiedAt: null, lastError: null },
          { sourceName: "bold_org", lastScrapedAt: "2026-03-27T22:05:00.000Z", itemsFound: 1, newItems: 1, status: "ok", errorMessage: null, loginRequired: false, authCapable: true, authStatus: "never_connected", connectedAt: null, lastVerifiedAt: null, lastError: null },
        ],
      }),
    );

    expect(summary.headline).not.toContain("paused until Fastweb is connected");
    expect(summary.detail.toLowerCase()).toContain("auth");
  });
});
