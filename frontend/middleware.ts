import { NextResponse, type NextRequest } from "next/server";

/** Role-based route protection. The cookie payload is only used for routing;
 *  the FastAPI backend verifies the JWT signature on every API call. */
function readToken(req: NextRequest): { role?: string; exp?: number } | null {
  const token = req.cookies.get("hst_token")?.value;
  if (!token) return null;
  try {
    const payload = token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/");
    const data = JSON.parse(atob(payload.padEnd(payload.length + ((4 - (payload.length % 4)) % 4), "=")));
    if (data.exp && data.exp * 1000 < Date.now()) return null;
    return data;
  } catch {
    return null;
  }
}

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;
  const data = readToken(req);
  const need = pathname.startsWith("/doctor") ? "doctor" : pathname.startsWith("/patient") ? "patient" : null;

  if (need) {
    if (!data) {
      const url = new URL("/login", req.url);
      url.searchParams.set("next", pathname);
      url.searchParams.set("role", need);
      return NextResponse.redirect(url);
    }
    if (data.role !== need) {
      return NextResponse.redirect(new URL(data.role === "doctor" ? "/doctor" : "/patient", req.url));
    }
  }
  if ((pathname === "/login" || pathname === "/register") && data?.role && !req.nextUrl.searchParams.has("expired")) {
    return NextResponse.redirect(new URL(data.role === "doctor" ? "/doctor" : "/patient", req.url));
  }
  return NextResponse.next();
}

export const config = { matcher: ["/doctor/:path*", "/patient/:path*", "/login", "/register"] };
