import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const revalidate = 0;

function browserUseBaseUrl(): string {
  return process.env.BROWSER_USE_API_URL || "http://localhost:8001";
}

function operatorHeaders(): Record<string, string> {
  const token = process.env.SCOUTSCHOLAR_OPERATOR_TOKEN?.trim();
  return token ? { "X-ScoutScholar-Operator-Token": token } : {};
}

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { source?: string };
    if (!body.source) {
      return NextResponse.json({ error: "Missing source" }, { status: 400 });
    }
    const response = await fetch(`${browserUseBaseUrl()}/sources/connect`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...operatorHeaders(),
      },
      body: JSON.stringify({ source: body.source }),
      cache: "no-store",
    });
    const payload = await response.json();
    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
