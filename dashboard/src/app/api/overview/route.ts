import { NextResponse } from "next/server";
import { fetchOverviewData } from "@/lib/queries";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export async function GET() {
  try {
    const overview = await fetchOverviewData();
    return NextResponse.json(overview);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json(
      {
        error: "Failed to load overview",
        details: message,
      },
      { status: 503 },
    );
  }
}
