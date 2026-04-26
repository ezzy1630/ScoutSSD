import { NextResponse } from "next/server";
import {
  createReviewEvent,
  saveEssayDraftForPreparation,
  savePreparationField,
  transitionPreparationStatus,
} from "@/lib/queries";

type ActionBody = {
  action: string;
  preparationId: string;
  preparationIds?: string[];
  scholarshipId?: string;
  fieldName?: string;
  value?: string | null;
  label?: string | null;
  sourceType?: string;
  sourceReference?: string | null;
  confidence?: number;
  required?: boolean;
  needsReview?: boolean;
  missingReason?: string | null;
  essayContent?: string;
  modelUsed?: string;
  note?: string | null;
  resumeStatus?: string;
};

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as ActionBody;

    if (!body.preparationId || !body.action) {
      if (!(body.action === "approve_batch" && body.preparationIds?.length)) {
        return NextResponse.json({ error: "Missing preparationId or action" }, { status: 400 });
      }
    }

    if (body.action === "approve_batch") {
      const preparationIds = body.preparationIds ?? [];
      await Promise.all(
        preparationIds.map(async (preparationId) => {
          await transitionPreparationStatus(preparationId, "approved_to_submit", { blocker_reason: null, needs_review: false });
          await createReviewEvent(preparationId, "approved_batch", {}, "user", body.note ?? null);
        }),
      );
      return NextResponse.json({ success: true, count: preparationIds.length });
    }

    if (body.action === "save_field") {
      if (!body.fieldName) {
        return NextResponse.json({ error: "Missing fieldName" }, { status: 400 });
      }

      await savePreparationField({
        preparationId: body.preparationId,
        fieldName: body.fieldName,
        label: body.label,
        value: body.value ?? null,
        sourceType: "human_verified",
        sourceReference: body.sourceReference ?? "dashboard_manual_review",
        confidence: 1,
        required: body.required,
        needsReview: false,
        missingReason: null,
      });
      await createReviewEvent(body.preparationId, "field_saved", { fieldName: body.fieldName, value: body.value ?? null });
      return NextResponse.json({ success: true });
    }

    if (body.action === "save_essay") {
      if (!body.scholarshipId || !body.essayContent) {
        return NextResponse.json({ error: "Missing scholarshipId or essayContent" }, { status: 400 });
      }

      const draftId = await saveEssayDraftForPreparation({
        preparationId: body.preparationId,
        scholarshipId: body.scholarshipId,
        content: body.essayContent,
        modelUsed: body.modelUsed,
        humanized: true,
      });
      await createReviewEvent(body.preparationId, "essay_saved", { draftId });
      return NextResponse.json({ success: true, draftId });
    }

    if (body.action === "approve") {
      await transitionPreparationStatus(body.preparationId, "approved_to_submit", { blocker_reason: null, needs_review: false });
      await createReviewEvent(body.preparationId, "approved", {}, "user", body.note ?? null);
      return NextResponse.json({ success: true });
    }

    if (body.action === "reject") {
      await transitionPreparationStatus(body.preparationId, "blocked_action_needed", { blocker_reason: body.note ?? "Rejected in dashboard", needs_review: true });
      await createReviewEvent(body.preparationId, "rejected", {}, "user", body.note ?? null);
      return NextResponse.json({ success: true });
    }

    if (body.action === "retry") {
      await transitionPreparationStatus(body.preparationId, body.resumeStatus ?? "preparing_fields", { blocker_reason: null, needs_review: false });
      await createReviewEvent(body.preparationId, "retry_requested", { resumeStatus: body.resumeStatus ?? "preparing_fields" }, "user", body.note ?? null);
      return NextResponse.json({ success: true });
    }

    if (body.action === "mark_email_verified") {
      await transitionPreparationStatus(body.preparationId, body.resumeStatus ?? "preparing_fields", { blocker_reason: null, needs_review: false });
      await createReviewEvent(body.preparationId, "email_verified", {}, "user", body.note ?? null);
      return NextResponse.json({ success: true });
    }

    return NextResponse.json({ error: "Unknown action" }, { status: 400 });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
