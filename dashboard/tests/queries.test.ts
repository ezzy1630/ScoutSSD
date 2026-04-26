import { describe, expect, it } from "vitest";
import {
  buildPreparationListQuery,
  classifyBlockerCategory,
  derivePreparationStatus,
  deriveSourceAuthCapability,
  mapOpportunityRow,
  mapPreparationDetailRow,
  partitionBlockedPreparations,
  summarizeOverviewRows,
} from "@/lib/queries";

describe("query helpers", () => {
  it("builds filtered preparation list queries", () => {
    const query = buildPreparationListQuery({ status: "ready_for_review", search: "fastweb", limit: 12, offset: 4 });

    expect(query.text).toContain("application_preparations");
    expect(query.text).toContain("ap.status = $1");
    expect(query.text).toContain("ILIKE");
    expect(query.values).toEqual(["ready_for_review", "%fastweb%", 12, 4]);
  });

  it("maps opportunity rows to dashboard cards", () => {
    const row = mapOpportunityRow({
      id: "sch-1",
      title: "Scholarship A",
      source: "fastweb",
      amount: "1000",
      deadline: "2026-04-01",
      score: "72.5",
      eligibility: "Undergraduate STEM",
      essay_prompt: "Why CS?",
      status: "scored",
      trust_score: "0.82",
      priority_score: "63.4",
      tier: "tier_b",
      prep_status: null,
      prep_blocker_reason: null,
      prep_id: null,
      source_url: "https://example.com",
    });

    expect(row.title).toBe("Scholarship A");
    expect(row.amount).toBe(1000);
    expect(row.priorityScore).toBe(63.4);
    expect(row.kind).toBe("opportunity");
  });

  it("maps preparation rows to review cards and summarizes overview rows", () => {
    const prep = mapPreparationDetailRow({
      prep_id: "prep-1",
      scholarship_id: "sch-1",
      status: "ready_for_review",
      platform_step: "review_step",
      tier: "tier_b",
      priority_score: "81.2",
      blocker_reason: "Login required to continue",
      needs_review: false,
      current_url: "https://example.com/app",
      listing_url: "https://example.com/listing",
      detail_url: "https://example.com/detail",
      application_url: "https://example.com/apply",
      verified_live_url: "https://example.com/verified",
      url_status: "login_required",
      essay_status: "grounded_ready",
      essay_prompt: "Prompt",
      essay_draft_id: "draft-1",
      scholarship_title: "Scholarship A",
      source: "fastweb",
      amount: "1000",
      deadline: "2026-04-01",
      source_url: "https://example.com",
      field_count: "5",
      required_count: "8",
      missing_count: "3",
      approved_count: "0",
      blocked_count: "0",
      last_event_at: "2026-03-27T18:00:00Z",
      review_summary: {
        approval_mode: "individual",
        ready_except_for: [],
      },
    });

    expect(prep.kind).toBe("preparation");
    expect(prep.missingCount).toBe(3);
    expect(prep.status).toBe("ready_for_review");
    expect((prep as { platformStep?: string | null }).platformStep).toBe("review_step");
    expect(prep.verifiedLiveUrl).toBe("https://example.com/verified");
    expect(prep.urlStatus).toBe("login_required");
    expect(prep.approvalMode).toBe("individual");
    expect(prep.blockerCategory).toBe("auth");

    const partitions = partitionBlockedPreparations([
      { ...prep, id: "prep-auth", blockerCategory: "auth" },
      { ...prep, id: "prep-generic", blockerCategory: "missing_data" },
    ]);
    expect(partitions.authBlockedQueue).toHaveLength(1);
    expect(partitions.blockedQueue).toHaveLength(1);

    const overview = summarizeOverviewRows({
      scholarshipCount: "13",
      preparationCounts: [
        { status: "ready_for_review", count: "2" },
        { status: "research_ready", count: "4" },
        { status: "blocked_action_needed", count: "1" },
      ],
      sourceRows: [
        {
          source_name: "fastweb",
          status: "ok",
          items_found: "5",
          new_items: "2",
          login_required: true,
          auth_status: "connected",
          connected_at: "2026-03-27T18:00:00Z",
        },
      ],
      systemEventCount: "7",
      opportunityCount: "11",
      reviewQueue: [
        {
          ...prep,
          approvalMode: "individual",
        },
      ],
      batchQueue: [
        {
          ...prep,
          id: "prep-2",
          approvalMode: "batch",
        },
      ],
      authBlockedQueue: [
        {
          ...prep,
          id: "prep-auth",
          blockerCategory: "auth",
        },
      ],
      blockedQueue: [
        {
          ...prep,
          id: "prep-generic",
          blockerCategory: "missing_data",
        },
      ],
    });

    expect(overview.totals.scholarships).toBe(13);
    expect(overview.pipeline.readyForReview).toBe(2);
    expect(overview.pipeline.researchReady).toBe(4);
    expect(overview.sources[0].sourceName).toBe("fastweb");
    expect(overview.sources[0].authCapable).toBe(true);
    expect(overview.sources[0].authStatus).toBe("connected");
    expect(overview.batchQueue[0]?.approvalMode).toBe("batch");
    expect(overview.authBlockedQueue[0]?.blockerCategory).toBe("auth");
    expect(overview.blockedQueue[0]?.blockerCategory).toBe("missing_data");
  });

  it("maps explicit review-summary blocker categories onto dashboard blocker categories", () => {
    const prep = mapPreparationDetailRow({
      prep_id: "prep-2",
      scholarship_id: "sch-2",
      status: "blocked_action_needed",
      tier: "tier_b",
      priority_score: "60",
      blocker_reason: null,
      needs_review: true,
      current_url: "https://example.com/app",
      listing_url: "https://example.com/listing",
      detail_url: "https://example.com/detail",
      application_url: null,
      verified_live_url: "https://example.com/verified",
      url_status: "verified",
      essay_status: "not_needed",
      essay_prompt: null,
      essay_draft_id: null,
      scholarship_title: "Scholarship B",
      source: "bold_org",
      amount: "2500",
      deadline: "2026-05-01",
      source_url: "https://example.com",
      field_count: "4",
      required_count: "4",
      missing_count: "0",
      approved_count: "0",
      blocked_count: "1",
      last_event_at: "2026-03-27T18:00:00Z",
      review_summary: {
        blocker_category: "missing_documents",
        approval_mode: null,
        ready_except_for: ["school"],
      },
    });

    expect(prep.blockerCategory).toBe("missing_data");
  });

  it("prefers blocker reason over stale auth summary when the item is ineligible", () => {
    const prep = mapPreparationDetailRow({
      prep_id: "prep-eligibility",
      scholarship_id: "sch-eligibility",
      status: "blocked_action_needed",
      tier: "tier_b",
      priority_score: "40",
      blocker_reason: "Eligibility mismatch: women only",
      needs_review: true,
      current_url: "https://example.com/app",
      listing_url: null,
      detail_url: null,
      application_url: null,
      verified_live_url: null,
      url_status: "verified",
      essay_status: "not_needed",
      essay_prompt: null,
      essay_draft_id: null,
      scholarship_title: "Eligibility Test",
      source: "scholarships360",
      amount: null,
      deadline: null,
      source_url: "https://example.com",
      field_count: "4",
      required_count: "4",
      missing_count: "0",
      approved_count: "0",
      blocked_count: "1",
      last_event_at: "2026-03-28T00:00:00Z",
      review_summary: { blocker_category: "auth_required", approval_mode: null, ready_except_for: [] },
    });

    expect(prep.blockerCategory).toBe("eligibility");
  });

  it("maps precise blocker categories into the existing dashboard buckets", () => {
    expect(
      mapPreparationDetailRow({
        prep_id: "prep-auth",
        scholarship_id: "sch-auth",
        status: "blocked_action_needed",
        tier: "tier_b",
        priority_score: "60",
        blocker_reason: null,
        needs_review: true,
        current_url: "https://example.com/app",
        listing_url: null,
        detail_url: null,
        application_url: null,
        verified_live_url: null,
        url_status: "login_required",
        essay_status: "not_needed",
        essay_prompt: null,
        essay_draft_id: null,
        scholarship_title: "Auth",
        source: "bold_org",
        amount: null,
        deadline: null,
        source_url: "https://example.com",
        field_count: "0",
        required_count: "0",
        missing_count: "0",
        approved_count: "0",
        blocked_count: "1",
        last_event_at: null,
        review_summary: { blocker_category: "auth_required" },
      }).blockerCategory,
    ).toBe("auth");

    expect(
      mapPreparationDetailRow({
        prep_id: "prep-docs",
        scholarship_id: "sch-docs",
        status: "blocked_action_needed",
        tier: "tier_b",
        priority_score: "60",
        blocker_reason: null,
        needs_review: true,
        current_url: "https://example.com/app",
        listing_url: null,
        detail_url: null,
        application_url: null,
        verified_live_url: null,
        url_status: "verified",
        essay_status: "not_needed",
        essay_prompt: null,
        essay_draft_id: null,
        scholarship_title: "Docs",
        source: "bold_org",
        amount: null,
        deadline: null,
        source_url: "https://example.com",
        field_count: "0",
        required_count: "0",
        missing_count: "0",
        approved_count: "0",
        blocked_count: "1",
        last_event_at: null,
        review_summary: { blocker_category: "missing_documents" },
      }).blockerCategory,
    ).toBe("missing_data");

    expect(
      mapPreparationDetailRow({
        prep_id: "prep-recommender",
        scholarship_id: "sch-recommender",
        status: "blocked_action_needed",
        tier: "tier_b",
        priority_score: "60",
        blocker_reason: null,
        needs_review: true,
        current_url: "https://example.com/app",
        listing_url: null,
        detail_url: null,
        application_url: null,
        verified_live_url: null,
        url_status: "verified",
        essay_status: "not_needed",
        essay_prompt: null,
        essay_draft_id: null,
        scholarship_title: "Recommender",
        source: "bold_org",
        amount: null,
        deadline: null,
        source_url: "https://example.com",
        field_count: "0",
        required_count: "0",
        missing_count: "0",
        approved_count: "0",
        blocked_count: "1",
        last_event_at: null,
        review_summary: { blocker_category: "recommender_required" },
      }).blockerCategory,
    ).toBe("missing_data");

    expect(
      mapPreparationDetailRow({
        prep_id: "prep-identity",
        scholarship_id: "sch-identity",
        status: "blocked_action_needed",
        tier: "tier_b",
        priority_score: "60",
        blocker_reason: null,
        needs_review: true,
        current_url: "https://example.com/app",
        listing_url: null,
        detail_url: null,
        application_url: null,
        verified_live_url: null,
        url_status: "verified",
        essay_status: "not_needed",
        essay_prompt: null,
        essay_draft_id: null,
        scholarship_title: "Identity",
        source: "bold_org",
        amount: null,
        deadline: null,
        source_url: "https://example.com",
        field_count: "0",
        required_count: "0",
        missing_count: "0",
        approved_count: "0",
        blocked_count: "1",
        last_event_at: null,
        review_summary: { blocker_category: "identity_required" },
      }).blockerCategory,
    ).toBe("missing_data");
  });

  it("keeps login-required preparations blocked during recompute", () => {
    expect(
      derivePreparationStatus({
        currentStatus: "research_ready",
        blockerReason: null,
        reviewSummary: { blocker_category: "auth_required" },
        verifiedLiveUrl: null,
        urlStatus: "login_required",
        missingCount: 0,
        essayPrompt: null,
        essayDraftId: null,
      }),
    ).toBe("blocked_action_needed");
  });

  it("keeps explicit verification and closed blockers in their buckets", () => {
    expect(
      classifyBlockerCategory({
        blockerReason: null,
        urlStatus: "verified",
        blockerKey: "verification_failed",
      }),
    ).toBe("verification");
    expect(
      classifyBlockerCategory({
        blockerReason: null,
        urlStatus: "closed",
        blockerKey: "closed",
      }),
    ).toBe("closed");
    expect(
      classifyBlockerCategory({
        blockerReason: null,
        urlStatus: "verified",
        blockerKey: "manual_review",
      }),
    ).toBe("manual");
  });

  it("maps gender and education mismatches to eligibility blockers", () => {
    const prep = mapPreparationDetailRow({
      prep_id: "prep-3",
      scholarship_id: "sch-3",
      status: "blocked_action_needed",
      tier: "tier_c",
      priority_score: "42",
      blocker_reason: "Gender mismatch: scholarship appears limited to women",
      needs_review: true,
      current_url: "https://example.com/app",
      listing_url: null,
      detail_url: null,
      application_url: null,
      verified_live_url: null,
      url_status: "research_needed",
      essay_status: "not_needed",
      essay_prompt: null,
      essay_draft_id: null,
      scholarship_title: "Scholarship C",
      source: "bold_org",
      amount: null,
      deadline: null,
      source_url: "https://example.com",
      field_count: "0",
      required_count: "0",
      missing_count: "0",
      approved_count: "0",
      blocked_count: "1",
      last_event_at: null,
      review_summary: {},
    });

    expect(prep.blockerCategory).toBe("eligibility");
  });

  it("treats known auth-connectable sources as connectable even without login_required", () => {
    expect(deriveSourceAuthCapability({ name: "bold_org" })).toBe(true);
    expect(deriveSourceAuthCapability({ name: "scholarships360" })).toBe(true);
    expect(deriveSourceAuthCapability({ name: "ucsc_financial_aid" })).toBe(false);
    expect(deriveSourceAuthCapability({ name: "custom_source", connectUrl: "https://example.com/login" })).toBe(true);
  });
});
