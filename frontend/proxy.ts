import { NextResponse, type NextRequest } from "next/server";

// Sends logged-out visitors to the login page. The real check is in FastAPI,
// which verifies the cookie on every request before giving any data.
export function proxy(request: NextRequest) {
  if (!request.cookies.has("jobpilot_session")) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
}

export const config = {
  matcher: ["/((?!api|login|_next|icon.svg).*)"],
};
