# AI Asset Hub Community frontend (multi-stage)
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci

FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Build-time API URL for SSR; override at runtime via env if needed
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
# Next parses middleware/segment `config` from the AST. A discarded field is a
# warning and exit 0, with defaults substituted. The shipping image executes
# this gate directly rather than relying on a separate host-side check.
RUN node scripts/next-build-assert-static-config.cjs

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
# The runner executes only `node server.js`; it does not need npm or npx.
# Remove npm's dependency tree from the shipping image, and apply every
# pending Alpine security patch (musl, busybox, zlib and OpenSSL included) —
# named packages drift as the base image's Alpine release moves, so patch
# whatever is actually installed rather than list package names and risk
# `apk upgrade` failing on one that no longer exists in the image.
RUN apk upgrade --no-cache \
    && rm -rf /usr/local/lib/node_modules/npm \
              /usr/local/bin/npm \
              /usr/local/bin/npx \
    && addgroup --system --gid 1001 nodejs && adduser --system --uid 1001 nextjs
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
USER nextjs
EXPOSE 3000
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"
CMD ["node", "server.js"]
