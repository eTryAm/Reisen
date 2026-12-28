import { NextRequest, NextResponse } from "next/server";
import {
  ASSETLINKS_PATH,
  CAPTAIN_HOSTNAME,
  CAPTAIN_MANIFEST_PATH,
  isCaptainHostname,
  resolveAssetLinksForHost,
  resolveCaptainRouteAction,
} from "@/lib/captain-routing";

const NOINDEX_HEADER = "noindex, nofollow";

function applyCaptainHeaders(response: NextResponse): NextResponse {
  response.headers.set("X-Robots-Tag", NOINDEX_HEADER);
  response.headers.set("Vary", "Host");
  return response;
}

export function middleware(request: NextRequest): NextResponse {
  // Rely strictly on the `Host` header (never untrusted multi-value `x-forwarded-host`).
  const rawHost = request.headers.get("host");

  if (request.nextUrl.pathname === ASSETLINKS_PATH) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      const response = new NextResponse(
        JSON.stringify({ error: "Method Not Allowed" }),
        {
          status: 405,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            Allow: "GET, HEAD",
            Vary: "Host",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
          },
        }
      );
      return isCaptainHostname(rawHost)
        ? applyCaptainHeaders(response)
        : response;
    }

    const result = resolveAssetLinksForHost(
      rawHost,
      process.env.CUSTOMER_ASSETLINKS_SHA256,
      process.env.CAPTAIN_ASSETLINKS_SHA256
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

    const response = new NextResponse(body, {
      status: result.status,
      headers,
    });
    return result.host === CAPTAIN_HOSTNAME
      ? applyCaptainHeaders(response)
      : response;
  }

  if (!isCaptainHostname(rawHost)) {
    return NextResponse.next();
  }

  const { pathname, search } = request.nextUrl;
  const action = resolveCaptainRouteAction(pathname, search);

  switch (action.type) {
    case "redirect": {
      const target = action.location.startsWith("/")
        ? new URL(action.location, request.url)
        : action.location;
      const response = NextResponse.redirect(target, action.status);
      response.headers.set("Cache-Control", "no-store");
      return applyCaptainHeaders(response);
    }

    case "rewrite": {
      const url = request.nextUrl.clone();
      url.pathname = action.pathname;
      const response = NextResponse.rewrite(url);
      if (action.pathname === CAPTAIN_MANIFEST_PATH) {
        response.headers.set(
          "Content-Type",
          "application/manifest+json; charset=utf-8"
        );
        response.headers.set(
          "Cache-Control",
          "public, max-age=0, must-revalidate"
        );
      }
      return applyCaptainHeaders(response);
    }

    case "robots": {
      const response = new NextResponse("User-agent: *\nDisallow: /\n", {
        status: 200,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "Cache-Control": "public, max-age=3600",
        },
      });
      return applyCaptainHeaders(response);
    }

    case "not_found": {
      const response = new NextResponse("Not Found", {
        status: 404,
        headers: {
          "Content-Type": "text/plain; charset=utf-8",
          "Cache-Control": "no-store",
        },
      });
      return applyCaptainHeaders(response);
    }

    case "allow":
    default: {
      return applyCaptainHeaders(NextResponse.next());
    }
  }
}

export const config = {
  matcher: ["/((?!_next/static|_next/image).*)"],
};
