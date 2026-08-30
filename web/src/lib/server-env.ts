// Server-only: never imported from a "use client" component. The dashboard
// JWT (SPEC.md §6) is minted out-of-band (api/scripts/mint_dashboard_token.py
// — there's no login flow) and lives only here, attached to upstream
// requests from Next.js's server. The browser calls same-origin routes
// under app/api/*, never the token directly — see those route handlers.

function requireEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`missing required env var: ${name}`);
  }
  return value;
}

export const CALIPER_API_URL = process.env.CALIPER_API_URL ?? "http://localhost:8000";

export function getCaliperApiToken(): string {
  return requireEnv("CALIPER_API_TOKEN");
}

export function getCaliperProjectId(): string {
  return requireEnv("CALIPER_PROJECT_ID");
}
