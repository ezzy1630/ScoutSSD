"use client";

import { useEffect, useState } from "react";
import { DashboardShell } from "@/components/dashboard-shell";
import { BlockedPanel } from "@/components/blocked-panel";
import { OpportunitiesPanel } from "@/components/opportunities-panel";
import { PipelinePanel } from "@/components/pipeline-panel";
import { ReviewPanel } from "@/components/review-panel";
import { ReviewQueuePanel } from "@/components/review-queue-panel";
import { SystemFeed } from "@/components/system-feed";
import type { ApplicationFieldCard, OverviewData, PreparationDetail } from "@/lib/types";

const REFRESH_INTERVAL_MS = Number(process.env.NEXT_PUBLIC_DASHBOARD_REFRESH_MS ?? 20_000);

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    cache: "no-store",
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `Request failed for ${url}`);
  }

  return response.json() as Promise<T>;
}

function normalizeSearch(value: string): string {
  return value.trim().toLowerCase();
}

function pickDashboardPreparationId(overview: OverviewData | null | undefined): string | null {
  if (!overview) return null;
  return overview.reviewQueue[0]?.id ?? overview.batchQueue[0]?.id ?? overview.researchQueue[0]?.id ?? overview.authBlockedQueue[0]?.id ?? overview.blockedQueue[0]?.id ?? null;
}

type Props = {
  initialOverview: OverviewData;
  initialDetail: PreparationDetail | null;
  initialLastUpdated: string;
};

export function DashboardApp({ initialOverview, initialDetail, initialLastUpdated }: Props) {
  const [overview, setOverview] = useState<OverviewData | null>(initialOverview);
  const [detail, setDetail] = useState<PreparationDetail | null>(initialDetail);
  const [search, setSearch] = useState("");
  const [lastUpdated, setLastUpdated] = useState<string | null>(initialLastUpdated);
  const [refreshing, setRefreshing] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [busyControl, setBusyControl] = useState<string | null>(null);
  const [busySource, setBusySource] = useState<string | null>(null);
  const [busyBatchApprove, setBusyBatchApprove] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>("Live review queue loaded.");
  const [selectedPreparationId, setSelectedPreparationId] = useState<string | null>(pickDashboardPreparationId(initialOverview));

  const refreshOverview = async () => {
    setRefreshing(true);
    try {
      const data = await fetchJson<OverviewData>("/api/overview");
      setOverview(data);
      setLastUpdated(new Date().toISOString());
      setStatusMessage(
        `Queue refreshed. ${data.totals.readyForReview} ready, ${data.authBlockedQueue.length} auth-blocked, ${data.blockedQueue.length} blocked.`,
      );
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to refresh dashboard.");
    } finally {
      setRefreshing(false);
    }
  };

  const refreshDetail = async (preparationId: string) => {
    try {
      const data = await fetchJson<{ preparation: PreparationDetail }>(`/api/preparations/${preparationId}`);
      setDetail(data.preparation);
    } catch {
      setDetail(null);
    }
  };

  useEffect(() => {
    const interval = window.setInterval(() => {
      void refreshOverview();
    }, REFRESH_INTERVAL_MS);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!overview) return;

    const availableIds = new Set(
      [...overview.reviewQueue, ...overview.researchQueue, ...overview.authBlockedQueue, ...overview.blockedQueue].map((item) => item.id),
    );
    if (!selectedPreparationId || !availableIds.has(selectedPreparationId)) {
      setSelectedPreparationId(pickDashboardPreparationId(overview));
    }
  }, [overview, selectedPreparationId]);

  useEffect(() => {
    if (selectedPreparationId) {
      void refreshDetail(selectedPreparationId);
    } else {
      setDetail(null);
    }
  }, [selectedPreparationId]);

  useEffect(() => {
    if (!selectedPreparationId) return;
    const interval = window.setInterval(() => {
      void refreshDetail(selectedPreparationId);
    }, REFRESH_INTERVAL_MS);
    return () => window.clearInterval(interval);
  }, [selectedPreparationId]);

  const handleAction = async (action: string, payload: Record<string, unknown> = {}) => {
    if (!selectedPreparationId) return;
    setBusyAction(action);
    try {
      await fetchJson("/api/actions", {
        method: "POST",
        body: JSON.stringify({
          action,
          preparationId: selectedPreparationId,
          ...payload,
        }),
      });
      await refreshOverview();
      await refreshDetail(selectedPreparationId);
      setStatusMessage(`Preparation action completed: ${action}.`);
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : `Preparation action failed: ${action}.`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleControl = async (action: "run_supervisor_tick" | "refresh_knowledge") => {
    setBusyControl(action);
    try {
      const response = await fetchJson<{ ok: boolean }>("/api/control", {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      await refreshOverview();
      if (selectedPreparationId) await refreshDetail(selectedPreparationId);
      setStatusMessage(action === "run_supervisor_tick" ? "Supervisor tick completed." : "Knowledge base refreshed.");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : `Control action failed: ${action}.`);
    } finally {
      setBusyControl(null);
    }
  };

  const handleConnectSource = async (sourceName: string) => {
    setBusySource(sourceName);
    try {
      const payload = await fetchJson<{ status?: string; pid?: number }>("/api/sources/connect", {
        method: "POST",
        body: JSON.stringify({ source: sourceName }),
      });
      await refreshOverview();
      setStatusMessage(
        payload.status === "connecting"
          ? `Opened a single local sign-in flow for ${sourceName}. If you were already signed in in Chrome, close Chrome first before reconnecting to import that session; otherwise finish login in the opened browser window, then close it.`
          : `Source connect updated for ${sourceName}.`,
      );
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : `Failed to connect ${sourceName}.`);
    } finally {
      setBusySource(null);
    }
  };

  const handleSaveField = async (field: ApplicationFieldCard, value: string) => {
    await handleAction(`field:${field.fieldName}`, {
      action: "save_field",
      fieldName: field.fieldName,
      value,
      label: field.label,
      sourceType: field.sourceType,
      sourceReference: field.sourceReference,
      confidence: field.confidence,
      required: field.required,
      needsReview: field.needsReview,
      missingReason: field.missingReason,
    });
  };

  const handleSaveEssay = async (content: string) => {
    if (!detail) return;
    await handleAction("essay", {
      action: "save_essay",
      scholarshipId: detail.scholarshipId,
      essayContent: content,
      modelUsed: "dashboard_manual_edit",
    });
  };

  const handleBatchApprove = async (preparationIds: string[]) => {
    if (preparationIds.length === 0) return;
    setBusyBatchApprove(true);
    try {
      await fetchJson("/api/actions", {
        method: "POST",
        body: JSON.stringify({
          action: "approve_batch",
          preparationIds,
        }),
      });
      await refreshOverview();
      if (selectedPreparationId) await refreshDetail(selectedPreparationId);
      setStatusMessage(`Approved ${preparationIds.length} batch-ready scholarships for submit review.`);
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Batch approval failed.");
    } finally {
      setBusyBatchApprove(false);
    }
  };

  const normalizedSearch = normalizeSearch(search);
  const filteredOverview = overview
    ? {
        ...overview,
        opportunities: overview.opportunities.filter((item) => {
          const haystack = [item.title, item.source, item.description, item.essayPrompt, item.eligibility, item.tier]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        reviewQueue: overview.reviewQueue.filter((item) => {
          const haystack = [item.title, item.source, item.blockerReason, item.essayPrompt].filter(Boolean).join(" ").toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        batchQueue: overview.batchQueue.filter((item) => {
          const haystack = [item.title, item.source, item.blockerReason, item.essayPrompt].filter(Boolean).join(" ").toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        researchQueue: overview.researchQueue.filter((item) => {
          const haystack = [item.title, item.source, item.blockerReason, item.essayPrompt].filter(Boolean).join(" ").toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        authBlockedQueue: overview.authBlockedQueue.filter((item) => {
          const haystack = [item.title, item.source, item.blockerReason, item.essayPrompt, item.blockerCategory, item.urlStatus]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        blockedQueue: overview.blockedQueue.filter((item) => {
          const haystack = [item.title, item.source, item.blockerReason, item.essayPrompt, item.blockerCategory, item.urlStatus]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
        feed: overview.feed.filter((item) => {
          const haystack = [item.eventType, item.message].join(" ").toLowerCase();
          return !normalizedSearch || haystack.includes(normalizedSearch);
        }),
      }
    : null;

  return (
    <DashboardShell
      overview={filteredOverview}
      lastUpdated={lastUpdated}
      refreshing={refreshing}
      search={search}
      statusMessage={statusMessage}
      busyControl={busyControl}
      onSearchChange={setSearch}
      onRefresh={refreshOverview}
      onRunSupervisor={() => handleControl("run_supervisor_tick")}
      onRefreshKnowledge={() => handleControl("refresh_knowledge")}
    >
      <PipelinePanel overview={filteredOverview} busySource={busySource} onConnectSource={handleConnectSource} />

      <div className="dashboard-grid">
        <div className="dashboard-column">
          <ReviewQueuePanel
            items={filteredOverview?.reviewQueue ?? []}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => setSelectedPreparationId(prepId)}
            title="Essay and high-attention review"
            description="Verified applications that still need individual approval."
          />
          <ReviewQueuePanel
            items={filteredOverview?.batchQueue ?? []}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => setSelectedPreparationId(prepId)}
            title="Batch approve"
            description="No-essay, low-risk, verified applications that can be approved in one pass."
            emptyCopy="No batch-approvable items right now."
            actionLabel={busyBatchApprove ? "Approving..." : "Approve all batch-ready"}
            onAction={() => handleBatchApprove((filteredOverview?.batchQueue ?? []).map((item) => item.id))}
            actionDisabled={busyBatchApprove}
          />
          <ReviewQueuePanel
            items={filteredOverview?.researchQueue ?? []}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => setSelectedPreparationId(prepId)}
            title="Research queue"
            description="Prepared opportunities that still need a verified live application path."
            emptyCopy="No research-ready items right now."
          />
          <BlockedPanel
            blocked={filteredOverview?.authBlockedQueue ?? []}
            title="Auth-blocked"
            description="Items that are ready except for login, reauthentication, or session recovery."
            emptyCopy="No auth-blocked items right now."
            search={normalizedSearch}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => setSelectedPreparationId(prepId)}
          />
          <OpportunitiesPanel
            opportunities={filteredOverview?.opportunities ?? []}
            search={normalizedSearch}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => {
              if (prepId) setSelectedPreparationId(prepId);
            }}
          />
        </div>

        <div className="dashboard-column dashboard-column-main">
          <ReviewPanel
            detail={detail}
            busyAction={busyAction}
            onSaveField={handleSaveField}
            onSaveEssay={handleSaveEssay}
            onApprove={() => handleAction("approve")}
            onReject={() => handleAction("reject", { note: "Rejected from dashboard review" })}
            onRetry={() => handleAction("retry", { resumeStatus: "preparing_fields" })}
            onEmailVerified={() => handleAction("mark_email_verified", { resumeStatus: "preparing_fields" })}
          />
        </div>

        <div className="dashboard-column">
          <BlockedPanel
            blocked={filteredOverview?.blockedQueue ?? []}
            title="Blocked"
            description="Items waiting on missing facts, essays, verification, or other non-auth blockers."
            emptyCopy="No blocked items right now."
            search={normalizedSearch}
            selectedPreparationId={selectedPreparationId}
            onSelect={(prepId) => setSelectedPreparationId(prepId)}
          />
          <SystemFeed feed={filteredOverview?.feed ?? []} />
        </div>
      </div>
    </DashboardShell>
  );
}
