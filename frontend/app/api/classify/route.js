import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request) {
  try {
    const formData = await request.formData().catch(() => null);
    if (!formData) {
      return NextResponse.json(
        { detail: "Invalid multipart form data." },
        { status: 400, headers: { "Cache-Control": "private, no-store" } }
      );
    }

    const file = formData.get("file");
    if (!file) {
      return NextResponse.json(
        { detail: "No image file provided under field 'file'." },
        { status: 400, headers: { "Cache-Control": "private, no-store" } }
      );
    }

    const backendBaseUrl = (process.env.PINCHER_API_URL || "http://localhost:8000").replace(/\/+$/, "");
    const backendUrl = new URL("/api/classify", backendBaseUrl);

    const outboundFormData = new FormData();
    outboundFormData.append("file", file);

    const response = await fetch(backendUrl, {
      method: "POST",
      body: outboundFormData,
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });

    const payload = await response.json().catch(() => null);

    if (!response.ok) {
      const errorDetail = payload?.detail || `Classification service error (${response.status})`;
      return NextResponse.json(
        { detail: errorDetail },
        { status: response.status, headers: { "Cache-Control": "private, no-store" } }
      );
    }

    return NextResponse.json(
      payload || { detail: "Invalid response from classification service." },
      { status: 200, headers: { "Cache-Control": "private, no-store" } }
    );
  } catch (err) {
    console.error("Classification proxy error:", err);
    return NextResponse.json(
      { detail: "AI classification service is temporarily unavailable. Please select category manually." },
      { status: 502, headers: { "Cache-Control": "private, no-store" } }
    );
  }
}
