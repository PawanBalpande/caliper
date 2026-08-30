import { NextResponse } from "next/server";
import { CALIPER_API_URL, getCaliperApiToken } from "@/lib/server-env";

/** Forwards a GET to the Caliper API with the dashboard bearer token
 * attached server-side. Used by the app/api/* route handlers so the
 * browser never sees the token — see server-env.ts.
 */
export async function proxyGet(path: string, search?: string): Promise<NextResponse> {
  const upstream = new URL(path, CALIPER_API_URL);
  if (search) upstream.search = search;

  const response = await fetch(upstream, {
    headers: { Authorization: `Bearer ${getCaliperApiToken()}` },
    cache: "no-store",
  });

  const body = await response.text();
  return new NextResponse(body, {
    status: response.status,
    headers: { "content-type": response.headers.get("content-type") ?? "application/json" },
  });
}
