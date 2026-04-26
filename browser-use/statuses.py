"""Canonical status values for the ScoutSSD pipeline."""


class PrepStatus:
    DISCOVERED = "discovered"
    NEEDS_QUALIFICATION = "needs_qualification"
    SCORED = "scored"
    RESEARCH_READY = "research_ready"
    PREPARING_FIELDS = "preparing_fields"
    PREPARING_ESSAY = "preparing_essay"
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED_TO_SUBMIT = "approved_to_submit"
    QUEUED_FOR_SUBMISSION = "queued_for_submission"
    SUBMITTED = "submitted"
    SUBMISSION_FAILED = "submission_failed"
    DENIED = "denied"
    BLOCKED_ACTION_NEEDED = "blocked_action_needed"
    EXPIRED = "expired"

    ALL = {
        DISCOVERED,
        NEEDS_QUALIFICATION,
        SCORED,
        RESEARCH_READY,
        PREPARING_FIELDS,
        PREPARING_ESSAY,
        READY_FOR_REVIEW,
        APPROVED_TO_SUBMIT,
        QUEUED_FOR_SUBMISSION,
        SUBMITTED,
        SUBMISSION_FAILED,
        DENIED,
        BLOCKED_ACTION_NEEDED,
        EXPIRED,
    }


class ScholarshipStatus:
    DISCOVERED = "discovered"
    SCORED = "scored"
    DRAFTING = "drafting"
    DRAFT_READY = "draft_ready"
    SUBMITTED = "submitted"
    AWARDED = "awarded"
    REJECTED = "rejected"
    EXPIRED = "expired"
