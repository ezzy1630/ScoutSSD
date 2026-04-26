import { NextResponse } from "next/server";
import { buildPreparationListQuery, mapPreparationDetailRow } from "@/lib/queries";
import { query } from "@/lib/db";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export async function GET(request: Request) {
  const url = new URL(request.url);
  const status = url.searchParams.get("status") ?? undefined;
  const search = url.searchParams.get("search") ?? undefined;
  const limit = Number(url.searchParams.get("limit") ?? "50");
  const offset = Number(url.searchParams.get("offset") ?? "0");

  try {
    const { text, values } = buildPreparationListQuery({ status, search, limit, offset });
    const result = await query(text, values);
    return NextResponse.json({
      preparations: result.rows.map(mapPreparationDetailRow),
      limit,
      offset,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json(
      {
        error: "Failed to load preparations",
        details: message,
      },
      { status: 503 },
    );
  }
}
