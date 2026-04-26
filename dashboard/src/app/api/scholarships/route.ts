import { NextResponse } from "next/server";
import {
  createReviewEvent,
  findPreparationIdByScholarshipId,
  listOpportunityCards,
  saveEssayDraftForPreparation,
  transitionPreparationStatus,
} from "@/lib/queries";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const status = searchParams.get("status");
  const limit = parseInt(searchParams.get("limit") || "50");
  const offset = parseInt(searchParams.get("offset") || "0");

  try {
    const scholarships = await listOpportunityCards({ status: status ?? undefined, limit, offset });

    return NextResponse.json({
      scholarships,
      total: scholarships.length,
      limit,
      offset,
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Unknown error";
    return NextResponse.json(
      { error: "Database connection failed", details: message },
      { status: 503 }
    );
  }
}

export async function POST(request: Request) {
  try {
    const { id, action, draft_content, preparationId, scholarshipId, note } = await request.json();
    const resolvedPreparationId = preparationId || (id ? await findPreparationIdByScholarshipId(id) : null);
    
    if (action === "submit") {
      if (!resolvedPreparationId) {
        return NextResponse.json({ success: false, error: "No preparation record found" }, { status: 404 });
      }
      await transitionPreparationStatus(resolvedPreparationId, "approved_to_submit", { blocker_reason: null, needs_review: false });
      await createReviewEvent(resolvedPreparationId, "approved", {}, "user", note ?? null);
      return NextResponse.json({ success: true, message: "Marked ready for human submit review." });
    }
    
    if (action === "approve") {
      if (!resolvedPreparationId) {
        return NextResponse.json({ success: false, error: "No preparation record found" }, { status: 404 });
      }
      await transitionPreparationStatus(resolvedPreparationId, "approved_to_submit", { blocker_reason: null, needs_review: false });
      await createReviewEvent(resolvedPreparationId, "approved", {}, "user", note ?? null);
      return NextResponse.json({ success: true, message: "Approved for submit review." });
    }
    
    if (action === "update_draft") {
      if (!resolvedPreparationId) {
        return NextResponse.json({ success: false, error: "No preparation record found" }, { status: 404 });
      }
      const actualScholarshipId = scholarshipId || id;
      if (!actualScholarshipId) {
        return NextResponse.json({ success: false, error: "Missing scholarshipId" }, { status: 400 });
      }
      const draftId = await saveEssayDraftForPreparation({
        preparationId: resolvedPreparationId,
        scholarshipId: actualScholarshipId,
        content: draft_content,
        modelUsed: "human_edited",
        humanized: true,
      });
      await createReviewEvent(resolvedPreparationId, "essay_saved", { draftId }, "user", note ?? null);
      return NextResponse.json({ success: true, message: "Draft updated!", draftId });
    }
    
    return NextResponse.json({ error: "Unknown action" }, { status: 400 });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
