import { NextResponse, type NextRequest } from "next/server";

import { LEGACY_VIEWS } from "@/components/layout/nav";

/**
 * Old Streamlit links (`/?view=quick`) get a real redirect before anything renders.
 * Unknown `view` values fall through to the home page.
 */
export function proxy(request: NextRequest) {
  const view = request.nextUrl.searchParams.get("view");
  const target = view ? LEGACY_VIEWS[view] : undefined;
  if (request.nextUrl.pathname !== "/" || !target) return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = target;
  url.search = "";
  return NextResponse.redirect(url, 307);
}

export const config = {
  matcher: "/",
};
