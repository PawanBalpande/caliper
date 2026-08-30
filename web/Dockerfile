FROM node:24-slim AS base
RUN corepack enable

FROM base AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
# CALIPER_* env vars aren't needed at build time — they're read at
# request time inside the app/api/* route handlers, not during
# `next build`'s static analysis/prerendering.
RUN pnpm build

FROM base AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
# node:*-slim already ships a "node" user at uid 1000 — reuse it rather
# than creating a second one at the same uid (which fails).
COPY --from=builder /app/public ./public
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
USER node

EXPOSE 3000
ENV PORT=3000
# Docker sets HOSTNAME to the container id automatically, and the Next.js
# standalone server binds to $HOSTNAME if set — without this override it
# listens on the container-id hostname's address instead of all
# interfaces, so nothing else (including the healthcheck, from inside the
# same container) can reach it.
ENV HOSTNAME="0.0.0.0"
CMD ["node", "server.js"]
