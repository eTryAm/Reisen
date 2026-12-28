import { NextRequest, NextResponse } from "next/server";
import {
  ASSETLINKS_PATH,
  resolveCustomerAssetLinks,
} from "@/lib/customer-assetlinks";

export function middleware(request: NextRequest): NextResponse {
  if (request.nextUrl.pathname !== ASSETLINKS_PATH) {
    return NextResponse.next();
  }

  if (request.method !== "GET" && request.method !== "HEAD") {
    return new NextResponse(JSON.stringify({ error: "Method Not Allowed" }), {
      status: 405,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        Allow: "GET, HEAD",
        Vary: "Host",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
      },
    });
  }

  // Rely strictly on the `Host` header (never `x-forwarded-host`).
  const result = resolveCustomerAssetLinks(
    request.headers.get("host"),
    process.env.CUSTOMER_ASSETLINKS_SHA256
  );

  const headers: Record<string, string> = {
    "Content-Type": "application/json; charset=utf-8",
    Vary: "Host",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control":
      result.status === 200 ? "public, max-age=300" : "no-store",
  };

  const body =
    result.status === 200
      ? JSON.stringify(result.body)
      : JSON.stringify({
          error: "Digital Asset Links not configured for this host",
        });

  return new NextResponse(body, {
    status: result.status,
    headers,
  });
}

export const config = {
  matcher: ["/.well-known/assetlinks.json"],
};
