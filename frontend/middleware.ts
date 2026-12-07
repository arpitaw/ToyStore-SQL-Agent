import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;

  // The login page must stay public
  if (pathname.startsWith("/admin/login")) {
    return NextResponse.next();
  }

  // Any other /admin page needs the session cookie
  if (!req.cookies.get("admin_session")) {
    return NextResponse.redirect(new URL("/admin/login", req.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/admin/:path*"],
};
