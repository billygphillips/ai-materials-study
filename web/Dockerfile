# Production web image: builds the static app, then serves it with Caddy.
# Build with context ./web (docker-compose.prod.yml does). VITE_API_URL is baked into the
# build: the public address of this site (the API is reached on the same address, under /api).
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM caddy:2.11-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
