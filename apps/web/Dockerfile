# Multi-stage production build. (Vercel doesn't use this — it's for the
# Docker/Render/Fly path where you host the web app yourself.)
FROM node:20-slim AS builder
WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .
# API base URL must be known at build time (NEXT_PUBLIC_* is inlined into the
# client bundle). Pass it as a build arg on the host.
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
RUN npm run build

FROM node:20-slim AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000

# Standalone output bundles a minimal server + only the deps it needs.
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

EXPOSE 3000
CMD node server.js
