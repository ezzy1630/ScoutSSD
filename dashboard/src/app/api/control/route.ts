import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const revalidate = 0;

type ControlBody = {
  action: "run_supervisor_tick" | "refresh_knowledge";
};

function browserUseBaseUrl(): string {
  return process.env.BROWSER_USE_API_URL || "http://localhost:8001";
}

function operatorHeaders(): Record<string, string> {
  const token = process.env.SCOUTSCHOLAR_OPERATOR_TOKEN?.trim();
  return token ? { "X-ScoutScholar-Operator-Token": token } : {};
}

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as ControlBody;
    const baseUrl = browserUseBaseUrl();

    if (body.action === "run_supervisor_tick") {
      const response = await fetch(`${baseUrl}/supervisor/tick`, {
        method: "POST",
        cache: "no-store",
        headers: operatorHeaders(),
      });
      const payload = await response.json();
      return NextResponse.json(payload, { status: response.status });
    }

    if (body.action === "refresh_knowledge") {
      const response = await fetch(`${baseUrl}/knowledge/refresh`, {
        method: "POST",
        cache: "no-store",
        headers: operatorHeaders(),
      });
      const payload = await response.json();
      return NextResponse.json(payload, { status: response.status });
    }

    return NextResponse.json({ error: "Unknown action" }, { status: 400 });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
