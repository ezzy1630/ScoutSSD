import { NextResponse } from "next/server";
import { fetchOverviewData } from "@/lib/queries";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export async function GET() {
  try {
    const overview = await fetchOverviewData();
    return NextResponse.json({
      total_scholarships: overview.totals.scholarships,
      total_amount: overview.totals.totalAmount,
      status_breakdown: overview.statusBreakdown,
      recent_submissions: [],
      sources: overview.sources,
      upcoming_deadlines: overview.opportunities.slice(0, 10).map((item) => ({
        id: item.id,
        title: item.title,
        amount: item.amount,
        deadline: item.deadline,
        status: item.status,
      })),
      overview,
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Unknown error";
    return NextResponse.json(
      { error: "Database connection failed", details: message, hint: "Is PostgreSQL running? Check docker compose ps." },
      { status: 503 }
    );
  }
}
