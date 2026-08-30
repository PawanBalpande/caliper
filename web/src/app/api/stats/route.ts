import type { NextRequest } from "next/server";
import { proxyGet } from "@/lib/proxy";
import { getCaliperProjectId } from "@/lib/server-env";

export async function GET(request: NextRequest) {
  return proxyGet(`/v1/projects/${getCaliperProjectId()}/stats`, request.nextUrl.search);
}
