FROM node:24-bookworm-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
WORKDIR /build
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && pnpm install --frozen-lockfile --ignore-scripts
COPY cloudflare.config.ts tsconfig.json vite.config.ts ./
COPY src/ src/
COPY public/ public/
ARG GITHUB_SHA=dev
RUN GITHUB_SHA="$GITHUB_SHA" pnpm run build

FROM base
WORKDIR /app
COPY docker/package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force \
    && mkdir /data && chown node:node /data
COPY --from=build /build/.cloudflare/output/v1/workers/default/ worker/
COPY docker/server.mjs LICENSE NOTICE ./
ENV NODE_ENV=production
USER node
EXPOSE 8787
CMD ["node", "server.mjs"]
