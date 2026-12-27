import { NextRequest, NextResponse } from "next/server";
import {
  CAPTAIN_MANIFEST_PATH,
  isCaptainHostname,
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
  if (!isCaptainHostname(request.headers.get("host"))) {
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
