import fs from "node:fs/promises";
import path from "node:path";
import { query } from "@/lib/db";
import {
  ApplicationFieldCard,
  BrowserRunCard,
  BlockerCategory,
  ManualSetupStatus,
  OpportunityCard,
  OverviewData,
  PreparationCard,
  PreparationDetail,
  PrepStatus,
  ReviewEventCard,
  SourceStatus,
  SystemFeedItem,
} from "@/lib/types";

type RawRow = Record<string, unknown>;

type ListFilters = {
  status?: string;
  search?: string;
  limit?: number;
  offset?: number;
};

const AUTH_CONNECTABLE_SOURCE_NAMES = new Set(["bold_org", "scholarships360"]);
const BLOCKER_KEY_TO_CATEGORY: Record<string, BlockerCategory> = {
  auth_required: "auth",
  auth: "auth",
  missing_fields: "missing_data",
  missing_documents: "missing_data",
  recommender_required: "missing_data",
  identity_required: "missing_data",
  missing_data: "missing_data",
  essay_overlap: "essay",
  essay: "essay",
  eligibility_mismatch: "eligibility",
  eligibility: "eligibility",
  verification_failed: "verification",
  verification: "verification",
  closed: "closed",
  manual_review: "manual",
  manual: "manual",
};

export function deriveSourceAuthCapability(input: {
  name: string;
  loginRequired?: boolean;
  connectUrl?: string | null;
  supportsAuth?: boolean;
  authCapable?: boolean;
}): boolean {
  return Boolean(
    input.authCapable ||
      input.loginRequired ||
      input.connectUrl ||
      input.supportsAuth ||
      AUTH_CONNECTABLE_SOURCE_NAMES.has(input.name),
  );
}

type OverviewSummaryInput = {
  scholarshipCount: string | number;
  preparationCounts: { status: string; count: string | number }[];
  sourceRows: {
    source_name: string;
    last_scraped_at?: string | null;
    items_found: string | number;
    new_items: string | number;
    status: string;
    error_message?: string | null;
    login_required?: boolean;
    auth_capable?: boolean;
    connect_url?: string | null;
    auth_status?: string | null;
    connected_at?: string | null;
    last_verified_at?: string | null;
    last_error?: string | null;
  }[];
  systemEventCount: string | number;
  opportunityCount: string | number;
  totalAmount?: string | number;
  opportunities?: OpportunityCard[];
  reviewQueue?: PreparationCard[];
  batchQueue?: PreparationCard[];
  researchQueue?: PreparationCard[];
  blockedQueue?: PreparationCard[];
  authBlockedQueue?: PreparationCard[];
  feed?: SystemFeedItem[];
  setup?: ManualSetupStatus;
};

function numberValue(value: unknown, fallback = 0): number {
  if (value === null || value === undefined || value === "") return fallback;
  const numeric = typeof value === "number" ? value : Number(value);
  return Number.isFinite(numeric) ? numeric : fallback;
}

function stringValue(value: unknown, fallback = ""): string {
  if (value === null || value === undefined) return fallback;
  return String(value);
}

function jsonValue<T>(value: unknown, fallback: T): T {
  if (value && typeof value === "object") return value as T;
  if (typeof value === "string") {
    try {
      return JSON.parse(value) as T;
    } catch {
      return fallback;
    }
  }
  return fallback;
}

function normalizeText(value: string | null | undefined): string {
  return (value ?? "").trim().toLowerCase();
}

function classifyReasonOrStatus(input: {
  blockerReason: string | null;
  urlStatus: string | null;
  missingCount?: number;
}): BlockerCategory {
  const reason = normalizeText(input.blockerReason);
  const urlStatus = normalizeText(input.urlStatus);
  const combined = `${reason} ${urlStatus}`;

  if (
    combined.includes("eligib")
    || combined.includes("ineligible")
    || combined.includes("qualification")
    || combined.includes("gender mismatch")
    || combined.includes("education-level mismatch")
    || combined.includes("graduate-only")
    || combined.includes("graduate only")
    || combined.includes("undergraduate-only")
    || combined.includes("undergraduate only")
  ) {
    return "eligibility";
  }
  if (combined.includes("login") || combined.includes("reauth") || combined.includes("sign in") || combined.includes("auth") || combined.includes("session")) {
    return "auth";
  }
  if (combined.includes("essay") || combined.includes("prompt") || combined.includes("draft") || combined.includes("writing")) {
    return "essay";
  }
  if (combined.includes("recommend") || combined.includes("reference") || combined.includes("recommender") || combined.includes("referee")) {
    return "manual";
  }
  if (combined.includes("missing") || combined.includes("incomplete") || combined.includes("field") || combined.includes("document") || combined.includes("info") || combined.includes("upload")) {
    return "missing_data";
  }
  if (combined.includes("close") || combined.includes("expired") || combined.includes("deadline")) {
    return "closed";
  }
  if (combined.includes("verify") || combined.includes("verification")) {
    return "verification";
  }
  if (combined.includes("manual") || combined.includes("review") || combined.includes("approval")) {
    return "manual";
  }
  if (typeof input.missingCount === "number" && input.missingCount > 0) {
    return "missing_data";
  }
  return "other";
}

export function classifyBlockerCategory(input: {
  blockerReason: string | null;
  urlStatus: string | null;
  missingCount?: number;
  blockerKey?: string | null;
}): BlockerCategory {
  const inferredCategory = classifyReasonOrStatus(input);
  if (inferredCategory === "eligibility") {
    return inferredCategory;
  }

  const blockerKey = normalizeText(input.blockerKey);
  if (blockerKey) {
    const mapped = BLOCKER_KEY_TO_CATEGORY[blockerKey];
    if (mapped) return mapped;
  }
  return inferredCategory;
}

export function partitionBlockedPreparations(items: PreparationCard[]): { authBlockedQueue: PreparationCard[]; blockedQueue: PreparationCard[] } {
  const authBlockedQueue = items.filter((item) => item.blockerCategory === "auth");
  const blockedQueue = items.filter((item) => item.blockerCategory !== "auth");
  return { authBlockedQueue, blockedQueue };
}

function buildSearchClause(search?: string, columns: string[] = [], values: unknown[] = []): string {
  if (!search) return "";
  const index = values.push(`%${search}%`);
  const pattern = `$${index}`;
  if (!columns.length) return "";
  return `(${columns.map((column) => `${column} ILIKE ${pattern}`).join(" OR ")})`;
}

function buildQueryBase(filters: ListFilters, baseJoin: string, orderBy: string): { text: string; values: unknown[] } {
  const values: unknown[] = [];
  const clauses: string[] = [];

  if (filters.status) {
    values.push(filters.status);
    clauses.push(`ap.status = $${values.length}`);
  }

  const searchClause = buildSearchClause(filters.search, ["s.title", "s.source", "COALESCE(s.essay_prompt, '')", "COALESCE(s.description, '')"], values);
  if (searchClause) clauses.push(searchClause);

  const limit = filters.limit ?? 50;
  const offset = filters.offset ?? 0;
  values.push(limit, offset);

  return {
    text: `
      ${baseJoin}
      ${clauses.length ? `WHERE ${clauses.join(" AND ")}` : ""}
      ${orderBy}
      LIMIT $${values.length - 1} OFFSET $${values.length}
    `,
    values,
  };
}

export function buildPreparationListQuery(filters: ListFilters = {}): { text: string; values: unknown[] } {
  return buildQueryBase(
    filters,
    `
      SELECT
        ap.id AS prep_id,
        ap.scholarship_id,
        ap.status,
        ap.tier,
        ap.priority_score,
        ap.needs_review,
        ap.blocker_reason,
        ap.platform_step,
        ap.current_url,
        ap.essay_status,
        ap.essay_draft_id,
        ap.review_summary,
        ap.screenshot_paths,
        ap.updated_at,
        s.title AS scholarship_title,
        s.source,
        s.amount,
        s.deadline,
        s.source_url,
        s.listing_url,
        s.detail_url,
        s.application_url,
        s.verified_live_url,
        s.url_status,
        s.essay_prompt,
        s.status AS scholarship_status,
        COALESCE(field_stats.field_count, 0) AS field_count,
        COALESCE(field_stats.required_count, 0) AS required_count,
        COALESCE(field_stats.missing_count, 0) AS missing_count,
        COALESCE(field_stats.review_count, 0) AS review_count,
        COALESCE(review_stats.approved_count, 0) AS approved_count,
        COALESCE(review_stats.blocked_count, 0) AS blocked_count,
        review_stats.last_event_at,
        d.content AS draft_content,
        d.word_count AS draft_word_count,
        d.humanized AS draft_humanized,
        d.model_used AS draft_model_used
      FROM application_preparations ap
      JOIN scholarships s ON s.id = ap.scholarship_id
      LEFT JOIN LATERAL (
        SELECT
          COUNT(*) AS field_count,
          COUNT(*) FILTER (WHERE required) AS required_count,
          COUNT(*) FILTER (WHERE required AND (value_text IS NULL OR value_text = '')) AS missing_count,
          COUNT(*) FILTER (WHERE needs_review) AS review_count
        FROM application_fields af
        WHERE af.preparation_id = ap.id
      ) field_stats ON TRUE
      LEFT JOIN LATERAL (
        SELECT
          COUNT(*) FILTER (WHERE event_type = 'approved') AS approved_count,
          COUNT(*) FILTER (WHERE event_type IN ('blocked', 'reject', 'rejected')) AS blocked_count,
          MAX(created_at) AS last_event_at
        FROM review_events re
        WHERE re.preparation_id = ap.id
      ) review_stats ON TRUE
      LEFT JOIN LATERAL (
        SELECT d.*
        FROM drafts d
        WHERE d.id = ap.essay_draft_id
        ORDER BY d.version DESC, d.created_at DESC
        LIMIT 1
      ) d ON TRUE
    `,
    `ORDER BY ap.priority_score DESC NULLS LAST, ap.updated_at DESC`,
  );
}

export function buildOpportunityListQuery(filters: ListFilters = {}): { text: string; values: unknown[] } {
  return buildQueryBase(
    filters,
    `
      SELECT
        s.id,
        s.title,
        s.source,
        s.amount,
        s.deadline,
        s.status,
        s.score,
        s.eligibility,
        s.essay_prompt,
        s.description,
        s.source_url,
        s.listing_url,
        s.detail_url,
        s.application_url,
        s.verified_live_url,
        s.url_status,
        ap.id AS prep_id,
        ap.status AS prep_status,
        ap.blocker_reason AS prep_blocker_reason,
        ap.priority_score,
        ap.tier,
        ap.needs_review,
        ap.review_summary,
        COALESCE(field_stats.total_fields, 0) AS total_fields,
        COALESCE(field_stats.required_fields, 0) AS required_fields,
        COALESCE(field_stats.missing_fields, 0) AS missing_fields
      FROM scholarships s
      LEFT JOIN application_preparations ap ON ap.scholarship_id = s.id
      LEFT JOIN LATERAL (
        SELECT
          COUNT(*) AS total_fields,
          COUNT(*) FILTER (WHERE required) AS required_fields,
          COUNT(*) FILTER (WHERE required AND (value_text IS NULL OR value_text = '')) AS missing_fields
        FROM application_fields af
        WHERE af.preparation_id = ap.id
      ) field_stats ON TRUE
    `,
    `ORDER BY COALESCE(ap.priority_score, s.score, 0) DESC NULLS LAST, s.deadline ASC NULLS LAST`,
  );
}

export function mapOpportunityRow(row: RawRow): OpportunityCard {
  return {
    kind: "opportunity",
    id: stringValue(row.id),
    title: stringValue(row.title),
    source: stringValue(row.source),
    amount: numberValue(row.amount),
    deadline: row.deadline ? stringValue(row.deadline) : null,
    status: stringValue(row.status),
    score: row.score === null || row.score === undefined ? null : numberValue(row.score),
    trustScore: row.trust_score === null || row.trust_score === undefined ? null : numberValue(row.trust_score),
    priorityScore: row.priority_score === null || row.priority_score === undefined ? null : numberValue(row.priority_score),
    tier: row.tier ? stringValue(row.tier) : null,
    eligibility: row.eligibility ? stringValue(row.eligibility) : null,
    essayPrompt: row.essay_prompt ? stringValue(row.essay_prompt) : null,
    description: row.description ? stringValue(row.description) : null,
    sourceUrl: row.source_url ? stringValue(row.source_url) : null,
    listingUrl: row.listing_url ? stringValue(row.listing_url) : null,
    detailUrl: row.detail_url ? stringValue(row.detail_url) : null,
    applicationUrl: row.application_url ? stringValue(row.application_url) : null,
    verifiedLiveUrl: row.verified_live_url ? stringValue(row.verified_live_url) : null,
    urlStatus: row.url_status ? stringValue(row.url_status) : null,
    prepId: row.prep_id ? stringValue(row.prep_id) : null,
    prepStatus: row.prep_status ? (stringValue(row.prep_status) as OpportunityCard["prepStatus"]) : null,
    prepBlockerReason: row.prep_blocker_reason ? stringValue(row.prep_blocker_reason) : null,
    fieldCompletion: {
      total: numberValue(row.total_fields),
      required: numberValue(row.required_fields),
      missing: numberValue(row.missing_fields),
    },
  };
}

export function mapPreparationDetailRow(row: RawRow): PreparationCard {
  const reviewSummary = jsonValue<Record<string, unknown>>(row.review_summary, {});
  return {
    kind: "preparation",
    id: stringValue(row.prep_id),
    scholarshipId: stringValue(row.scholarship_id),
    title: stringValue(row.scholarship_title),
    source: stringValue(row.source),
    amount: numberValue(row.amount),
    deadline: row.deadline ? stringValue(row.deadline) : null,
    status: stringValue(row.status) as PreparationCard["status"],
    tier: row.tier ? stringValue(row.tier) : null,
    priorityScore: numberValue(row.priority_score),
    needsReview: Boolean(row.needs_review),
    blockerReason: row.blocker_reason ? stringValue(row.blocker_reason) : null,
    blockerCategory: classifyBlockerCategory({
      blockerReason: row.blocker_reason ? stringValue(row.blocker_reason) : null,
      urlStatus: row.url_status ? stringValue(row.url_status) : null,
      missingCount: numberValue(row.missing_count),
      blockerKey: reviewSummary.blocker_category ? String(reviewSummary.blocker_category) : null,
    }),
    platformStep: row.platform_step ? stringValue(row.platform_step) : null,
    currentUrl: row.current_url ? stringValue(row.current_url) : null,
    sourceUrl: row.source_url ? stringValue(row.source_url) : null,
    listingUrl: row.listing_url ? stringValue(row.listing_url) : null,
    detailUrl: row.detail_url ? stringValue(row.detail_url) : null,
    applicationUrl: row.application_url ? stringValue(row.application_url) : null,
    verifiedLiveUrl: row.verified_live_url ? stringValue(row.verified_live_url) : null,
    urlStatus: row.url_status ? stringValue(row.url_status) : null,
    essayPrompt: row.essay_prompt ? stringValue(row.essay_prompt) : null,
    essayStatus: stringValue(row.essay_status),
    essayDraftId: row.essay_draft_id ? stringValue(row.essay_draft_id) : null,
    essayDraftContent: row.draft_content ? String(row.draft_content) : null,
    essayDraftPreview: row.draft_content ? String(row.draft_content).slice(0, 800) : null,
    draftWordCount: row.draft_word_count === null || row.draft_word_count === undefined ? null : numberValue(row.draft_word_count),
    draftHumanized: row.draft_humanized === null || row.draft_humanized === undefined ? null : Boolean(row.draft_humanized),
    draftModelUsed: row.draft_model_used ? stringValue(row.draft_model_used) : null,
    fieldCount: numberValue(row.field_count),
    requiredCount: numberValue(row.required_count),
    missingCount: numberValue(row.missing_count),
    reviewCount: numberValue(row.review_count),
    approvalMode:
      reviewSummary.approval_mode === "batch" || reviewSummary.approval_mode === "individual"
        ? (String(reviewSummary.approval_mode) as PreparationCard["approvalMode"])
        : null,
    readyExceptFor: Array.isArray(reviewSummary.ready_except_for)
      ? reviewSummary.ready_except_for.map((item) => String(item))
      : [],
    fieldCompletion: {
      total: numberValue(row.field_count),
      required: numberValue(row.required_count),
      missing: numberValue(row.missing_count),
      review: numberValue(row.review_count),
    },
    lastEventAt: row.last_event_at ? stringValue(row.last_event_at) : null,
  };
}

export function derivePreparationStatus(input: {
  currentStatus: string;
  blockerReason: string | null;
  reviewSummary: Record<string, unknown>;
  verifiedLiveUrl: string | null;
  urlStatus: string | null;
  missingCount: number;
  essayPrompt: string | null;
  essayDraftId: string | null;
}): PrepStatus {
  if (["approved_to_submit", "submitted", "failed"].includes(input.currentStatus)) {
    return input.currentStatus as PrepStatus;
  }

  const reviewBlockerKey = input.reviewSummary.blocker_category ? String(input.reviewSummary.blocker_category) : null;
  const urlStatus = stringValue(input.urlStatus);
  if (reviewBlockerKey && BLOCKER_KEY_TO_CATEGORY[normalizeText(reviewBlockerKey)]) {
    return "blocked_action_needed";
  }

  if (input.blockerReason || reviewBlockerKey === "auth_required" || ["login_required", "dead", "closed"].includes(urlStatus)) {
    return "blocked_action_needed";
  }
  if (!input.verifiedLiveUrl || urlStatus !== "verified") {
    return "research_ready";
  }
  if (input.missingCount > 0) {
    return "blocked_action_needed";
  }
  if (input.essayPrompt && !input.essayDraftId) {
    return "preparing_essay";
  }
  return "ready_for_review";
}

export function summarizeOverviewRows(input: OverviewSummaryInput): OverviewData {
  const statusBreakdown = input.preparationCounts.map((item) => ({
    status: item.status,
    count: numberValue(item.count),
  }));

  const statusMap = new Map(statusBreakdown.map((item) => [item.status, item.count]));

  return {
    totals: {
      scholarships: numberValue(input.scholarshipCount),
      opportunities: numberValue(input.opportunityCount),
      readyForReview: statusMap.get("ready_for_review") ?? 0,
      researchReady: statusMap.get("research_ready") ?? 0,
      blocked: statusMap.get("blocked_action_needed") ?? 0,
      approvedToSubmit: statusMap.get("approved_to_submit") ?? 0,
      submitted: statusMap.get("submitted") ?? 0,
      totalAmount: numberValue(input.totalAmount),
      systemEvents: numberValue(input.systemEventCount),
    },
    pipeline: {
      scholarships: numberValue(input.scholarshipCount),
      opportunities: numberValue(input.opportunityCount),
      readyForReview: statusMap.get("ready_for_review") ?? 0,
      researchReady: statusMap.get("research_ready") ?? 0,
      blocked: statusMap.get("blocked_action_needed") ?? 0,
      approvedToSubmit: statusMap.get("approved_to_submit") ?? 0,
      submitted: statusMap.get("submitted") ?? 0,
      totalAmount: numberValue(input.totalAmount),
      systemEvents: numberValue(input.systemEventCount),
    },
    statusBreakdown,
    opportunities: input.opportunities ?? [],
    reviewQueue: input.reviewQueue ?? [],
    batchQueue: input.batchQueue ?? [],
    researchQueue: input.researchQueue ?? [],
    authBlockedQueue: input.authBlockedQueue ?? [],
    blockedQueue: input.blockedQueue ?? [],
    sources: input.sourceRows.map((row) => ({
      sourceName: row.source_name,
      lastScrapedAt: row.last_scraped_at ?? null,
      itemsFound: numberValue(row.items_found),
      newItems: numberValue(row.new_items),
      status: row.status,
      errorMessage: row.error_message ?? null,
      loginRequired: Boolean(row.login_required),
      authCapable: deriveSourceAuthCapability({
        name: row.source_name,
        loginRequired: Boolean(row.login_required),
        authCapable: Boolean(row.auth_capable),
      }),
      connectUrl: row.connect_url ?? null,
      authStatus: row.auth_status ?? null,
      connectedAt: row.connected_at ?? null,
      lastVerifiedAt: row.last_verified_at ?? null,
      lastError: row.last_error ?? null,
    })),
    setup: input.setup ?? {
      documentsDirectory: "",
      documentFiles: [],
      authSourcesNeedingConnection: [],
    },
    feed: input.feed ?? [],
  };
}

export async function listOpportunityCards(filters: ListFilters = {}): Promise<OpportunityCard[]> {
  const { text, values } = buildOpportunityListQuery(filters);
  const result = await query(text, values);
  return result.rows.map(mapOpportunityRow);
}

export async function listPreparationCards(filters: ListFilters = {}): Promise<PreparationCard[]> {
  const { text, values } = buildPreparationListQuery(filters);
  const result = await query(text, values);
  return result.rows.map(mapPreparationDetailRow);
}

export async function listSystemFeed(limit = 25): Promise<SystemFeedItem[]> {
  const result = await query(
    `
      SELECT id, event_type, message, metadata, created_at
      FROM system_events
      ORDER BY created_at DESC
      LIMIT $1
    `,
    [limit],
  );
  return result.rows.map((row) => ({
    id: stringValue(row.id),
    eventType: stringValue(row.event_type),
    message: stringValue(row.message),
    createdAt: stringValue(row.created_at),
    metadata: jsonValue<Record<string, unknown>>(row.metadata, {}),
  }));
}

export async function listSourceStatus(): Promise<SourceStatus[]> {
  const trackingResult = await query(
    `
      SELECT DISTINCT ON (source_name) source_name, last_scraped_at, items_found, new_items, status, error_message
      FROM source_tracking
      ORDER BY source_name, last_scraped_at DESC NULLS LAST
    `,
  );
  const connectionsResult = await query(
    `
      SELECT source_name, status, connected_at, last_verified_at, last_error
      FROM source_connections
    `,
  );
  const repoRoot = path.resolve(process.cwd(), "..");
  const configDir = path.join(repoRoot, "source_configs");
  const configEntries = await fs.readdir(configDir);
  const configMap = new Map<
    string,
    {
      loginRequired: boolean;
      authCapable: boolean;
      connectUrl: string | null;
    }
  >();
  for (const entry of configEntries) {
    if (!entry.endsWith(".json")) continue;
    const raw = await fs.readFile(path.join(configDir, entry), "utf8");
    const parsed = JSON.parse(raw) as {
      name: string;
      login_required?: boolean;
      connect_url?: string | null;
      supports_auth?: boolean;
      auth_capable?: boolean;
    };
    configMap.set(parsed.name, {
      loginRequired: Boolean(parsed.login_required),
      authCapable: deriveSourceAuthCapability({
        name: parsed.name,
        loginRequired: parsed.login_required,
        connectUrl: parsed.connect_url,
        supportsAuth: parsed.supports_auth,
        authCapable: parsed.auth_capable,
      }),
      connectUrl: parsed.connect_url ?? null,
    });
  }

  const trackingMap = new Map(
    trackingResult.rows.map((row) => [
      stringValue(row.source_name),
      {
        lastScrapedAt: row.last_scraped_at ? stringValue(row.last_scraped_at) : null,
        itemsFound: numberValue(row.items_found),
        newItems: numberValue(row.new_items),
        status: stringValue(row.status),
        errorMessage: row.error_message ? stringValue(row.error_message) : null,
      },
    ]),
  );
  const connectionMap = new Map(
    connectionsResult.rows.map((row) => [
      stringValue(row.source_name),
      {
        authStatus: stringValue(row.status),
        connectedAt: row.connected_at ? stringValue(row.connected_at) : null,
        lastVerifiedAt: row.last_verified_at ? stringValue(row.last_verified_at) : null,
        lastError: row.last_error ? stringValue(row.last_error) : null,
      },
    ]),
  );

  const sourceNames = new Set([...configMap.keys(), ...trackingMap.keys(), ...connectionMap.keys()]);
  return [...sourceNames].sort().map((sourceName) => {
    const tracking = trackingMap.get(sourceName);
    const connection = connectionMap.get(sourceName);
    const config = configMap.get(sourceName);
    return {
      sourceName,
      lastScrapedAt: tracking?.lastScrapedAt ?? null,
      itemsFound: tracking?.itemsFound ?? 0,
      newItems: tracking?.newItems ?? 0,
      status: tracking?.status ?? "idle",
      errorMessage: tracking?.errorMessage ?? null,
      loginRequired: config?.loginRequired ?? false,
      authCapable: config?.authCapable ?? false,
      connectUrl: config?.connectUrl ?? null,
      authStatus: config?.authCapable ? connection?.authStatus ?? "never_connected" : "not_required",
      connectedAt: connection?.connectedAt ?? null,
      lastVerifiedAt: connection?.lastVerifiedAt ?? null,
      lastError: connection?.lastError ?? null,
    };
  });
}

async function listManualSetupStatus(sources: SourceStatus[]): Promise<ManualSetupStatus> {
  const repoRoot = path.resolve(process.cwd(), "..");
  const documentsDirectory = process.env.SCOUTSCHOLAR_DOCUMENTS_DIR || path.join(repoRoot, "data", "application-docs");

  let documentFiles: string[] = [];
  try {
    const entries = await fs.readdir(documentsDirectory, { withFileTypes: true });
    documentFiles = entries
      .filter((entry) => entry.isFile() && !entry.name.startsWith("."))
      .map((entry) => entry.name)
      .sort();
  } catch {
    documentFiles = [];
  }

  return {
    documentsDirectory,
    documentFiles,
    authSourcesNeedingConnection: sources
      .filter((source) => (source.authCapable ?? source.loginRequired) && source.authStatus !== "connected")
      .map((source) => ({
        sourceName: source.sourceName,
        connectUrl: source.connectUrl ?? null,
        authStatus: source.authStatus,
      })),
  };
}

export async function fetchOverviewData(): Promise<OverviewData> {
  const [
    scholarshipCountResult,
    opportunityCountResult,
    totalAmountResult,
    prepCountResult,
    sourceRows,
    feed,
    opportunities,
    reviewReadyQueue,
    researchQueue,
    blockedQueue,
  ] = await Promise.all([
    query("SELECT COUNT(*) AS count FROM scholarships"),
    query(
      `SELECT COUNT(*) AS count
       FROM scholarships
       WHERE status NOT IN ('submitted', 'awarded', 'rejected', 'expired')`,
    ),
    query("SELECT COALESCE(SUM(amount), 0) AS total FROM scholarships WHERE amount IS NOT NULL"),
    query("SELECT status, COUNT(*) AS count FROM application_preparations GROUP BY status"),
    listSourceStatus(),
    listSystemFeed(20),
    listOpportunityCards({ limit: 12 }),
    listPreparationCards({ status: "ready_for_review", limit: 12 }),
    listPreparationCards({ status: "research_ready", limit: 12 }),
    listPreparationCards({ status: "blocked_action_needed", limit: 24 }),
  ]);

  const setup = await listManualSetupStatus(sourceRows);

  const batchQueue = reviewReadyQueue.filter((item) => item.approvalMode === "batch");
  const reviewQueue = reviewReadyQueue.filter((item) => item.approvalMode !== "batch");
  const blockedPartitions = partitionBlockedPreparations(blockedQueue);

  return summarizeOverviewRows({
    scholarshipCount: scholarshipCountResult.rows[0]?.count ?? 0,
    preparationCounts: prepCountResult.rows,
      sourceRows: sourceRows.map((row) => ({
        source_name: row.sourceName,
        last_scraped_at: row.lastScrapedAt,
        items_found: row.itemsFound,
        new_items: row.newItems,
        status: row.status,
        error_message: row.errorMessage,
        login_required: row.loginRequired,
        auth_capable: row.authCapable ?? false,
        connect_url: row.connectUrl ?? null,
        auth_status: row.authStatus,
        connected_at: row.connectedAt,
        last_verified_at: row.lastVerifiedAt,
        last_error: row.lastError,
      })),
    systemEventCount: feed.length,
    opportunityCount: opportunityCountResult.rows[0]?.count ?? 0,
    totalAmount: totalAmountResult.rows[0]?.total ?? 0,
    opportunities,
    reviewQueue,
    batchQueue,
    researchQueue,
    authBlockedQueue: blockedPartitions.authBlockedQueue.slice(0, 12),
    blockedQueue: blockedPartitions.blockedQueue.slice(0, 12),
    setup,
    feed,
  });
}

export async function fetchPreparationDetail(preparationId: string): Promise<PreparationDetail | null> {
  const result = await query(
    `
      SELECT
        ap.id AS prep_id,
        ap.scholarship_id,
        ap.status,
        ap.tier,
        ap.priority_score,
        ap.needs_review,
        ap.blocker_reason,
        ap.platform_step,
        ap.current_url,
        ap.essay_status,
        ap.essay_draft_id,
        ap.updated_at,
        ap.review_summary,
        s.title AS scholarship_title,
        s.source,
        s.amount,
        s.deadline,
        s.source_url,
        s.listing_url,
        s.detail_url,
        s.application_url,
        s.verified_live_url,
        s.url_status,
        s.essay_prompt,
        COALESCE(field_stats.field_count, 0) AS field_count,
        COALESCE(field_stats.required_count, 0) AS required_count,
        COALESCE(field_stats.missing_count, 0) AS missing_count,
        COALESCE(field_stats.review_count, 0) AS review_count,
        COALESCE(review_stats.last_event_at, NULL) AS last_event_at,
        d.content AS draft_content,
        d.word_count AS draft_word_count,
        d.humanized AS draft_humanized,
        d.model_used AS draft_model_used
      FROM application_preparations ap
      JOIN scholarships s ON s.id = ap.scholarship_id
      LEFT JOIN LATERAL (
        SELECT
          COUNT(*) AS field_count,
          COUNT(*) FILTER (WHERE required) AS required_count,
          COUNT(*) FILTER (WHERE required AND (value_text IS NULL OR value_text = '')) AS missing_count,
          COUNT(*) FILTER (WHERE needs_review) AS review_count
        FROM application_fields af
        WHERE af.preparation_id = ap.id
      ) field_stats ON TRUE
      LEFT JOIN LATERAL (
        SELECT MAX(created_at) AS last_event_at
        FROM review_events re
        WHERE re.preparation_id = ap.id
      ) review_stats ON TRUE
      LEFT JOIN LATERAL (
        SELECT d.*
        FROM drafts d
        WHERE d.id = ap.essay_draft_id
        ORDER BY d.version DESC, d.created_at DESC
        LIMIT 1
      ) d ON TRUE
      WHERE ap.id = $1
      LIMIT 1
    `,
    [preparationId],
  );

  const row = result.rows[0];
  if (!row) return null;

  const fieldsResult = await query(
    `
      SELECT id, field_name, label, value_text, source_type, source_reference, confidence, needs_review, required, missing_reason
      FROM application_fields
      WHERE preparation_id = $1
      ORDER BY required DESC, field_name ASC
    `,
    [preparationId],
  );
  const reviewEventsResult = await query(
    `
      SELECT id, event_type, actor, comment, payload, created_at
      FROM review_events
      WHERE preparation_id = $1
      ORDER BY created_at DESC
    `,
    [preparationId],
  );
  const browserRunsResult = await query(
    `
      SELECT
        id,
        COALESCE(source_name, source) AS source,
        status,
        COALESCE(current_url, last_url) AS last_url,
        COALESCE(phase, last_action) AS last_action,
        screenshot_path,
        COALESCE(details, metadata) AS metadata,
        created_at,
        updated_at
      FROM browser_runs
      WHERE preparation_id = $1
         OR scholarship_id = (SELECT scholarship_id FROM application_preparations WHERE id = $1)
      ORDER BY created_at DESC
    `,
    [preparationId],
  );

  const base = mapPreparationDetailRow(row);
  return {
    ...base,
    fields: fieldsResult.rows.map((field) => ({
      id: stringValue(field.id),
      fieldName: stringValue(field.field_name),
      label: field.label ? stringValue(field.label) : null,
      value: field.value_text ? stringValue(field.value_text) : null,
      sourceType: stringValue(field.source_type),
      sourceReference: field.source_reference ? stringValue(field.source_reference) : null,
      confidence: numberValue(field.confidence, 1),
      needsReview: Boolean(field.needs_review),
      required: Boolean(field.required),
      missingReason: field.missing_reason ? stringValue(field.missing_reason) : null,
    })) satisfies ApplicationFieldCard[],
    reviewEvents: reviewEventsResult.rows.map((event) => ({
      id: stringValue(event.id),
      eventType: stringValue(event.event_type),
      actor: stringValue(event.actor),
      comment: event.comment ? stringValue(event.comment) : null,
      payload: jsonValue<Record<string, unknown>>(event.payload, {}),
      createdAt: stringValue(event.created_at),
    })) satisfies ReviewEventCard[],
    browserRuns: browserRunsResult.rows.map((run) => ({
      id: stringValue(run.id),
      source: stringValue(run.source),
      status: stringValue(run.status),
      lastUrl: run.last_url ? stringValue(run.last_url) : null,
      lastAction: run.last_action ? stringValue(run.last_action) : null,
      screenshotPath: run.screenshot_path ? stringValue(run.screenshot_path) : null,
      metadata: jsonValue<Record<string, unknown>>(run.metadata, {}),
      createdAt: stringValue(run.created_at),
      updatedAt: run.updated_at ? stringValue(run.updated_at) : null,
    })) satisfies BrowserRunCard[],
  };
}

export async function createReviewEvent(
  preparationId: string,
  eventType: string,
  payload: Record<string, unknown> = {},
  actor = "user",
  comment: string | null = null,
): Promise<void> {
  await query(
    `
      INSERT INTO review_events (preparation_id, event_type, actor, comment, payload)
      VALUES ($1, $2, $3, $4, $5)
    `,
    [preparationId, eventType, actor, comment, payload],
  );
}

async function recomputePreparationStatus(preparationId: string): Promise<void> {
  const result = await query(
    `
      SELECT
        ap.id,
        ap.status,
        ap.essay_draft_id,
        ap.blocker_reason,
        ap.review_summary,
        s.essay_prompt,
        s.verified_live_url,
        s.url_status,
        COALESCE(field_stats.required_count, 0) AS required_count,
        COALESCE(field_stats.missing_count, 0) AS missing_count
      FROM application_preparations ap
      JOIN scholarships s ON s.id = ap.scholarship_id
      LEFT JOIN LATERAL (
        SELECT
          COUNT(*) FILTER (WHERE required) AS required_count,
          COUNT(*) FILTER (WHERE required AND (value_text IS NULL OR value_text = '')) AS missing_count
        FROM application_fields af
        WHERE af.preparation_id = ap.id
      ) field_stats ON TRUE
      WHERE ap.id = $1
      LIMIT 1
    `,
    [preparationId],
  );

  const row = result.rows[0];
  if (!row) return;

  const currentStatus = stringValue(row.status);
  if (["approved_to_submit", "submitted", "failed"].includes(currentStatus)) return;

  const nextStatus = derivePreparationStatus({
    currentStatus,
    blockerReason: row.blocker_reason ? stringValue(row.blocker_reason) : null,
    reviewSummary: jsonValue<Record<string, unknown>>(row.review_summary, {}),
    verifiedLiveUrl: row.verified_live_url ? stringValue(row.verified_live_url) : null,
    urlStatus: row.url_status ? stringValue(row.url_status) : null,
    missingCount: numberValue(row.missing_count),
    essayPrompt: row.essay_prompt ? stringValue(row.essay_prompt) : null,
    essayDraftId: row.essay_draft_id ? stringValue(row.essay_draft_id) : null,
  });

  await query(
    `
      UPDATE application_preparations
      SET status = $2,
          updated_at = NOW()
      WHERE id = $1
    `,
    [preparationId, nextStatus],
  );
}

export async function savePreparationField(input: {
  preparationId: string;
  fieldName: string;
  label?: string | null;
  value?: string | null;
  sourceType: string;
  sourceReference?: string | null;
  confidence?: number;
  required?: boolean;
  needsReview?: boolean;
  missingReason?: string | null;
}): Promise<void> {
  await query(
    `
      INSERT INTO application_fields (
        preparation_id, field_name, label, value_text, source_type, source_reference,
        confidence, needs_review, required, missing_reason
      )
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
      ON CONFLICT (preparation_id, field_name) DO UPDATE SET
        label = EXCLUDED.label,
        value_text = EXCLUDED.value_text,
        source_type = EXCLUDED.source_type,
        source_reference = EXCLUDED.source_reference,
        confidence = EXCLUDED.confidence,
        needs_review = EXCLUDED.needs_review,
        required = EXCLUDED.required,
        missing_reason = EXCLUDED.missing_reason,
        updated_at = NOW()
    `,
    [
      input.preparationId,
      input.fieldName,
      input.label ?? input.fieldName,
      input.value ?? null,
      input.sourceType,
      input.sourceReference ?? null,
      input.confidence ?? 1,
      input.needsReview ?? false,
      input.required ?? false,
      input.missingReason ?? null,
    ],
  );

  await recomputePreparationStatus(input.preparationId);
}

export async function saveEssayDraftForPreparation(input: {
  preparationId: string;
  scholarshipId: string;
  content: string;
  modelUsed?: string;
  humanized?: boolean;
}): Promise<string> {
  const draftResult = await query(
    `
      SELECT COALESCE(MAX(version), 0) AS version
      FROM drafts
      WHERE scholarship_id = $1
    `,
    [input.scholarshipId],
  );
  const version = numberValue(draftResult.rows[0]?.version) + 1;
  const wordCount = input.content.trim() ? input.content.trim().split(/\s+/).length : 0;

  const insertResult = await query(
    `
      INSERT INTO drafts (scholarship_id, version, content, word_count, model_used, humanized)
      VALUES ($1, $2, $3, $4, $5, $6)
      RETURNING id
    `,
    [input.scholarshipId, version, input.content, wordCount, input.modelUsed ?? "dashboard_manual_edit", input.humanized ?? false],
  );
  const draftId = stringValue(insertResult.rows[0]?.id);

  await query(
    `
      UPDATE application_preparations
      SET essay_draft_id = $2,
          essay_status = 'grounded_ready',
          updated_at = NOW()
      WHERE id = $1
    `,
    [input.preparationId, draftId],
  );

  await recomputePreparationStatus(input.preparationId);
  return draftId;
}

export async function findPreparationIdByScholarshipId(scholarshipId: string): Promise<string | null> {
  const result = await query(
    `
      SELECT id
      FROM application_preparations
      WHERE scholarship_id = $1
      LIMIT 1
    `,
    [scholarshipId],
  );
  const row = result.rows[0];
  return row ? stringValue(row.id) : null;
}

export async function transitionPreparationStatus(
  preparationId: string,
  nextStatus: string,
  patch: Record<string, unknown> = {},
): Promise<void> {
  const patchKeys = Object.keys(patch);
  const setFragments = patchKeys.map((key, index) => `${key} = $${index + 3}`);
  const values = [preparationId, nextStatus, ...Object.values(patch)];
  await query(
    `
      UPDATE application_preparations
      SET status = $2,
          updated_at = NOW()
          ${setFragments.length ? `, ${setFragments.join(", ")}` : ""}
      WHERE id = $1
    `,
    values,
  );
}
