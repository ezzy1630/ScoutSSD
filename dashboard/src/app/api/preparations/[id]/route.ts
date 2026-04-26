import { NextResponse } from "next/server";
import { fetchPreparationDetail } from "@/lib/queries";

export async function GET(_: Request, { params }: { params: { id: string } }) {
  try {
    const detail = await fetchPreparationDetail(params.id);
    if (!detail) {
      return NextResponse.json({ error: "Preparation not found" }, { status: 404 });
    }
    return NextResponse.json({ preparation: detail });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json(
      {
        error: "Failed to load preparation",
        details: message,
      },
      { status: 503 },
    );
  }
}
