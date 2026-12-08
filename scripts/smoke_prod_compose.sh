#!/usr/bin/env bash
# End-to-end check of docker-compose.prod.yml on a Docker host (used by CI and by hand).
# Run from the repo root: scripts/smoke_prod_compose.sh
# Uses its own project name and a temporary env file; removes everything (volumes too) at the end.
# Needs: docker compose, curl, jq. Plain HTTP on HTTP_PORT (default 8080); no TLS is tested.
set -euo pipefail

PORT="${HTTP_PORT:-8080}"
PROJECT=amsprod-smoke
WORK="$(mktemp -d)"
ENVFILE="$WORK/env"
dc() { docker compose -p "$PROJECT" --env-file "$1" -f docker-compose.prod.yml "${@:2}"; }
cleanup() { dc "$ENVFILE" down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$WORK"; }
trap cleanup EXIT
step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*" >&2; dc "$ENVFILE" logs --tail 40 >&2 || true; exit 1; }

secret() { openssl rand -hex 24; }
cat > "$ENVFILE" <<ENV
SITE_ADDRESS=:80
PUBLIC_URL=http://localhost:$PORT
POSTGRES_PASSWORD=$(secret)
RESEARCHER_TOKEN=$(secret)
COMPLETION_SECRET=$(secret)
GIT_COMMIT=smoke
STUDY_CONFIGS=config/strategy_demo.yaml,config/hints_demo.yaml
LOAD_DEMO_DATASET=false
HTTP_PORT=$PORT
HTTPS_PORT=8443
ENV
BASE="http://localhost:$PORT"

step "1. The example file with its placeholders is refused"
cp .env.production.example "$WORK/placeholders"
printf 'HTTP_PORT=%s\nHTTPS_PORT=8443\n' "$PORT" >> "$WORK/placeholders"
if dc "$WORK/placeholders" up -d --build >"$WORK/refusal.log" 2>&1; then
  cat "$WORK/refusal.log"; fail "the stack started with placeholder values"
fi
dc "$WORK/placeholders" logs preflight > "$WORK/preflight.log" 2>&1 || true
grep -q "cannot start" "$WORK/preflight.log" || { cat "$WORK/refusal.log"; fail "no refusal message"; }
[ -z "$(dc "$WORK/placeholders" ps -q db)" ] || fail "the database was started despite the refusal"
echo "refused, database never started"
dc "$WORK/placeholders" down -v --remove-orphans >/dev/null 2>&1 || true

step "2. Missing required variables are refused by Compose itself"
printf 'HTTP_PORT=%s\n' "$PORT" > "$WORK/empty"
if dc "$WORK/empty" config >/dev/null 2>&1; then fail "compose accepted an empty environment"; fi
echo "refused"

step "3. Build and start with real secrets"
dc "$ENVFILE" up -d --build --wait --wait-timeout 300
dc "$ENVFILE" ps

step "4. The web server serves the app and proxies the API (same origin)"
curl -fsS "$BASE/" | grep -qi "<div id=\"root\"" || fail "index page missing"
curl -fsS "$BASE/studies/strategy_demo/anything" | grep -qi "<div id=\"root\"" || fail "history fallback missing"
curl -fsS "$BASE/health" | grep -q smoke || fail "health does not show the commit"
curl -fsS "$BASE/health/db" >/dev/null
curl -fsS -o /dev/null "$BASE/api/studies"
# The build holds the right API address: the public address.
docker compose -p "$PROJECT" --env-file "$ENVFILE" -f docker-compose.prod.yml exec -T web \
  sh -c "grep -rl 'localhost:$PORT' /srv/assets | head -1" | grep -q assets || fail "VITE_API_URL not baked into the build"

step "4b. Framing is limited to this site (FRAME_ANCESTORS empty)"
csp=$(curl -fsSI "$BASE/" | tr -d '\r' | grep -i '^content-security-policy:' || true)
echo "$csp"
echo "$csp" | grep -q "frame-ancestors 'self'" || fail "no frame-ancestors header"
echo "$csp" | grep -q "http" && fail "frame-ancestors lists another origin by default"

step "5. Start a session through the web server"
TOKEN=$(curl -fsS -X POST "$BASE/api/studies/strategy_demo/sessions" -H 'content-type: application/json' \
  -d '{"participant_id":"smoke-1","experiment_id":"smoke"}' | jq -r .token)
[ -n "$TOKEN" ] && [ "$TOKEN" != null ] || fail "no token"
session() { curl -fsS "$BASE/api/session" -H "Authorization: Bearer $TOKEN" >/dev/null; }
session

step "6. A forged X-Forwarded-For does not give a new rate-limit bucket"
codes=""
for i in $(seq 1 12); do
  codes="$codes $(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/studies/hints_demo/sessions" \
    -H 'content-type: application/json' -H "X-Forwarded-For: 10.9.$i.1, 10.8.$i.1" \
    -d "{\"participant_id\":\"smoke-ip-$i\",\"experiment_id\":\"smoke\"}")"
done
echo "status codes:$codes"
echo "$codes" | grep -q 429 || fail "no 429: forged addresses were trusted"

step "6b. Caddy's logs keep method and path, but no client address, query string or header (API stopped: 502)"
dc "$ENVFILE" stop api
for i in 1 2 3; do
  curl -s -o /dev/null -w '%{http_code} ' "$BASE/api/studies?secretquery=zz9plural&who=marker77" \
    -H "X-Forwarded-For: 203.0.113.77" -H "Cookie: sessionmarker=abc123" -H "X-Probe: headermarker42"
done; echo
sleep 1
dc "$ENVFILE" logs web > "$WORK/caddy.log" 2>&1
grep -q "502\|dial tcp\|no upstreams\|unhealthy\|lookup api" "$WORK/caddy.log" || { cat "$WORK/caddy.log"; fail "Caddy logged no error for the failed proxy call (is the test still testing something?)"; }
for needle in 203.0.113.77 secretquery zz9plural marker77 sessionmarker headermarker42 remote_ip client_ip; do
  ! grep -q "$needle" "$WORK/caddy.log" || { cat "$WORK/caddy.log"; fail "Caddy's log contains $needle"; }
done
# The line still says which route failed: the method and the path, without the query string.
grep -q '"method": "GET", "uri": "/api/studies"}' "$WORK/caddy.log" || { cat "$WORK/caddy.log"; fail "Caddy's error line lost the method and path (or kept the query string)"; }
# The visitor here is the host as the container sees it (the Docker gateway): never in the log.
gw=$(docker network inspect "${PROJECT}_default" -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}')
! grep -q "$gw" "$WORK/caddy.log" || fail "Caddy's log contains the visitor's address"
echo "error logged with method and path; no address, query or header in it"
dc "$ENVFILE" start api
dc "$ENVFILE" up -d --wait --wait-timeout 300

step "7. Restart everything; the session is still there"
dc "$ENVFILE" restart
dc "$ENVFILE" up -d --wait --wait-timeout 300
session

step "8. down then up keeps the data (named volume)"
dc "$ENVFILE" down
dc "$ENVFILE" up -d --wait --wait-timeout 300
session

step "9. Backup and restore"
dc "$ENVFILE" exec -T db pg_dump -U study -d study -Fc > "$WORK/backup.dump"
[ -s "$WORK/backup.dump" ] || fail "empty backup"
dc "$ENVFILE" exec -T db createdb -U study restore_check
dc "$ENVFILE" exec -T db pg_restore -U study -d restore_check --no-owner < "$WORK/backup.dump"
n=$(dc "$ENVFILE" exec -T db psql -U study -d restore_check -Atc "select count(*) from sessions where participant_id = 'smoke-1'" | tr -d '\r')
[ "$n" = "1" ] || fail "the restored copy has $n sessions for smoke-1"
echo "restored copy holds the session"

echo; echo "ALL CHECKS PASSED"
