import { formatRelativeAge } from "@/lib/format";
import type { OverviewData } from "@/lib/types";

export function sourceTone(status: string | null | undefined): "success" | "warning" | "danger" | "neutral" {
  if (status === "ok" || status === "connected" || status === "verified" || status === "not_required") return "success";
  if (status === "never_connected") return "warning";
  if (status === "error") return "danger";
  if (status === "disabled" || status === "reauth_required" || status === "expired" || status === "connecting") return "warning";
  if (status === "dead" || status === "failed") return "danger";
  return "neutral";
}

export function describeSourceActivity(source: { itemsFound: number; newItems: number }): string {
  if (source.newItems > 0) {
    return `${source.newItems} new / ${source.itemsFound} found`;
  }
  if (source.itemsFound > 0) {
    return `${source.itemsFound} found`;
  }
  return "No new items";
}

export function feedTone(eventType: string): "success" | "warning" | "danger" | "neutral" {
  if (eventType === "preparation_updated" || eventType === "knowledge_sync" || eventType === "discovery_run") {
    return "success";
  }
  if (eventType === "preview_failed") {
    return "warning";
  }
  if (eventType === "supervisor_error") {
    return "danger";
  }
  return "neutral";
}

export function pickPrimaryPreparationId(overview: OverviewData | null | undefined): string | null {
  if (!overview) return null;
  return overview.reviewQueue[0]?.id ?? overview.batchQueue[0]?.id ?? overview.researchQueue[0]?.id ?? overview.blockedQueue[0]?.id ?? null;
}

export function buildAutomationSummary(
  overview: OverviewData | null | undefined,
  nowIso = new Date().toISOString(),
): {
  headline: string;
  detail: string;
} {
  if (!overview) {
    return {
      headline: "Waiting for live dashboard data",
      detail: "The control plane will populate once the overview query succeeds.",
    };
  }

  const totalNewItems = overview.sources.reduce((sum, source) => sum + source.newItems, 0);
  const activeSources = overview.sources.filter((source) => source.status === "ok").length;
  const fastweb = overview.sources.find((source) => source.sourceName === "fastweb");
  const latestEvent = overview.feed[0];
  const latestEventLabel = latestEvent ? formatRelativeAge(latestEvent.createdAt, nowIso) : "no recent events";

  const authBlockedSources = overview.sources.filter((source) => source.loginRequired && source.authStatus !== "connected");

  if (authBlockedSources.length > 0) {
    return {
      headline: "Some login-gated sources need attention, but the autonomous pipeline is still running",
      detail: `${authBlockedSources.map((source) => source.sourceName).join(", ")} need authentication · ${activeSources} active sources · ${overview.totals.readyForReview} ready · ${overview.totals.researchReady} research-ready · ${overview.totals.blocked} blocked · last event ${latestEventLabel}`,
    };
  }

  if (totalNewItems > 0) {
    return {
      headline: `${totalNewItems} new scholarships discovered in the latest source pass`,
      detail: `${activeSources} active sources · ${overview.totals.readyForReview} ready · ${overview.totals.researchReady} research-ready · ${overview.totals.blocked} blocked · last event ${latestEventLabel}`,
    };
  }

  if (overview.totals.readyForReview > 0 || overview.totals.researchReady > 0 || overview.totals.blocked > 0) {
    return {
      headline: "No new scholarships found in the latest pass, but the prep queue is active",
      detail: `${activeSources} active sources · ${overview.totals.readyForReview} ready · ${overview.totals.researchReady} research-ready · ${overview.totals.blocked} blocked · last event ${latestEventLabel}`,
    };
  }

  return {
    headline: "Supervisor live and waiting on the next discovery pass",
    detail: `${activeSources} active sources · ${overview.totals.opportunities} open opportunities · last event ${latestEventLabel}`,
  };
}
