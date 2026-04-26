export type PrepStatus =
  | "new"
  | "needs_qualification"
  | "qualified"
  | "preparing_fields"
  | "preparing_essay"
  | "research_ready"
  | "blocked_action_needed"
  | "ready_for_review"
  | "approved_to_submit"
  | "submitted"
  | "failed";

export type BlockerCategory =
  | "auth"
  | "missing_data"
  | "essay"
  | "eligibility"
  | "verification"
  | "manual"
  | "closed"
  | "other";

export interface OpportunityCard {
  kind: "opportunity";
  id: string;
  title: string;
  source: string;
  amount: number;
  deadline: string | null;
  status: string;
  score: number | null;
  trustScore: number | null;
  priorityScore: number | null;
  tier: string | null;
  eligibility: string | null;
  essayPrompt: string | null;
  description: string | null;
  sourceUrl: string | null;
  listingUrl: string | null;
  detailUrl: string | null;
  applicationUrl: string | null;
  verifiedLiveUrl: string | null;
  urlStatus: string | null;
  prepId: string | null;
  prepStatus: PrepStatus | null;
  prepBlockerReason: string | null;
  fieldCompletion: {
    total: number;
    required: number;
    missing: number;
  };
}

export interface ApplicationFieldCard {
  id: string;
  fieldName: string;
  label: string | null;
  value: string | null;
  sourceType: string;
  sourceReference: string | null;
  confidence: number;
  needsReview: boolean;
  required: boolean;
  missingReason: string | null;
}

export interface ReviewEventCard {
  id: string;
  eventType: string;
  actor: string;
  comment: string | null;
  payload: Record<string, unknown>;
  createdAt: string;
}

export interface BrowserRunCard {
  id: string;
  source: string;
  status: string;
  lastUrl: string | null;
  lastAction: string | null;
  screenshotPath: string | null;
  metadata: Record<string, unknown>;
  createdAt: string;
  updatedAt: string | null;
}

export interface PreparationCard {
  kind: "preparation";
  id: string;
  scholarshipId: string;
  title: string;
  source: string;
  amount: number;
  deadline: string | null;
  status: PrepStatus;
  tier: string | null;
  priorityScore: number;
  needsReview: boolean;
  blockerReason: string | null;
  blockerCategory: BlockerCategory;
  platformStep: string | null;
  currentUrl: string | null;
  sourceUrl: string | null;
  listingUrl: string | null;
  detailUrl: string | null;
  applicationUrl: string | null;
  verifiedLiveUrl: string | null;
  urlStatus: string | null;
  essayPrompt: string | null;
  essayStatus: string;
  essayDraftId: string | null;
  essayDraftContent: string | null;
  essayDraftPreview: string | null;
  draftWordCount: number | null;
  draftHumanized: boolean | null;
  draftModelUsed: string | null;
  fieldCount: number;
  requiredCount: number;
  missingCount: number;
  reviewCount: number;
  approvalMode: "batch" | "individual" | null;
  readyExceptFor: string[];
  fieldCompletion: {
    total: number;
    required: number;
    missing: number;
    review: number;
  };
  lastEventAt: string | null;
}

export interface SystemFeedItem {
  id: string;
  eventType: string;
  message: string;
  createdAt: string;
  metadata: Record<string, unknown>;
}

export interface SourceStatus {
  sourceName: string;
  lastScrapedAt: string | null;
  itemsFound: number;
  newItems: number;
  status: string;
  errorMessage: string | null;
  loginRequired: boolean;
  authCapable?: boolean;
  connectUrl?: string | null;
  authStatus: string | null;
  connectedAt: string | null;
  lastVerifiedAt: string | null;
  lastError: string | null;
}

export interface ManualSetupStatus {
  documentsDirectory: string;
  documentFiles: string[];
  authSourcesNeedingConnection: Array<{
    sourceName: string;
    connectUrl: string | null;
    authStatus: string | null;
  }>;
}

export interface PipelineSummary {
  scholarships: number;
  opportunities: number;
  readyForReview: number;
  researchReady: number;
  blocked: number;
  approvedToSubmit: number;
  submitted: number;
  totalAmount: number;
  systemEvents: number;
}

export interface OverviewData {
  totals: PipelineSummary;
  pipeline: PipelineSummary;
  statusBreakdown: { status: string; count: number }[];
  opportunities: OpportunityCard[];
  reviewQueue: PreparationCard[];
  batchQueue: PreparationCard[];
  researchQueue: PreparationCard[];
  authBlockedQueue: PreparationCard[];
  blockedQueue: PreparationCard[];
  sources: SourceStatus[];
  setup: ManualSetupStatus;
  feed: SystemFeedItem[];
}

export interface PreparationDetail extends PreparationCard {
  fields: ApplicationFieldCard[];
  reviewEvents: ReviewEventCard[];
  browserRuns: BrowserRunCard[];
}
