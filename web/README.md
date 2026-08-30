# Caliper dashboard

Next.js 15 (App Router) frontend for Caliper. See the [repo root README](../README.md)
for the quickstart (seeding a project, minting a dashboard token) and
[SPEC.md](../SPEC.md) §11 for the screen-by-screen design.

## Local development

```bash
cp .env.local.example .env.local   # fill in CALIPER_API_TOKEN / CALIPER_PROJECT_ID
pnpm install
pnpm dev
```

Requires the API running (`docker compose up -d postgres redis api worker` from the
repo root, or `CALIPER_API_URL=http://localhost:8000` if it's already up).

```bash
pnpm lint     # biome check
pnpm build    # also runs tsc via next build
```
