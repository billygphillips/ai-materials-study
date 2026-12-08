// End-to-end tests: a real browser against the real API (uvicorn, SQLite) and the built app.
//
//   cd web && npx playwright install chromium   # once
//   cd web && npm run e2e
//
// The config starts both servers itself on fixed local ports, with a fresh database file each
// run, and stops them afterwards. It needs `uv` (the API runs from the repo root).
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

// The ports can be changed (E2E_API_PORT, E2E_WEB_PORT) so two checkouts can run this at once.
const API_PORT = Number(process.env.E2E_API_PORT ?? 8765)
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 4175)
const API_URL = `http://127.0.0.1:${API_PORT}`
const WEB_URL = `http://127.0.0.1:${WEB_PORT}`
const DB_FILE = join(tmpdir(), `studyrig-e2e-${API_PORT}.db`)

// A second API and site for the redirect variant (embed.spec.js): one study whose config
// redirects at the end and renames the link parameters. It is separate so the studies list
// of the main servers keeps showing just the two demos. Its ports are the main ones plus one.
const REDIRECT_API_PORT = API_PORT + 1
const REDIRECT_WEB_PORT = WEB_PORT + 1
const REDIRECT_API_URL = `http://127.0.0.1:${REDIRECT_API_PORT}`
const REDIRECT_WEB_URL = `http://127.0.0.1:${REDIRECT_WEB_PORT}`
const REDIRECT_DB_FILE = join(tmpdir(), `studyrig-e2e-${REDIRECT_API_PORT}.db`)
const REDIRECT_DIST = join(tmpdir(), `studyrig-e2e-dist-${REDIRECT_WEB_PORT}`)

// Session seeds for the test API (e2e/seeded_app.py). Fixed locally so a failure repeats; in CI
// each run gets its own base (from the run number) to keep exploring attention-item placements.
// Set E2E_SEED_BASE to repeat a CI run. Printed once so a failing run can be reproduced.
const SEED_BASE =
  process.env.E2E_SEED_BASE ??
  (process.env.GITHUB_RUN_NUMBER ? String(Number(process.env.GITHUB_RUN_NUMBER) * 1000) : '1000')
if (!process.env.TEST_WORKER_INDEX) console.log(`E2E_SEED_BASE=${SEED_BASE}`)

export default defineConfig({
  testDir: './e2e',
  // One worker: the tests share one API and one database, and each session is a long walk.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 120_000,
  // The default 5 s is too short when the machine is busy (a full pytest run alongside, a
  // loaded CI runner); a slow answer is not a failure.
  expect: { timeout: 15_000 },
  reporter: [['list']],
  use: {
    baseURL: WEB_URL,
    trace: 'retain-on-failure',
    // The iframe test frames the local app from a made-up public-looking origin; Chromium 141 and
    // later block that as a public page reaching a local address. A real embedder and server
    // are both public, so the check is switched off for this test run only (see
    // docs-site/docs/embedding.md, "Chrome and local addresses").
    launchOptions: { args: ['--disable-features=LocalNetworkAccessChecks'] },
  },
  webServer: [
    {
      // The API with the three demo studies and a new, empty database. Its session seeds repeat from run
      // to run (e2e/seeded_app.py), so a failure can be reproduced; E2E_SEED_BASE tries others.
      command:
        `rm -f '${DB_FILE}' && uv run alembic upgrade head && ` +
        `uv run uvicorn web.e2e.seeded_app:app --no-access-log --host 127.0.0.1 --port ${API_PORT}`,
      cwd: '..',
      url: `${API_URL}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        DATABASE_URL: `sqlite:///${DB_FILE}`,
        STUDY_CONFIGS: 'config/strategy_demo.yaml,config/hints_demo.yaml,config/arms_demo.yaml',
        CORS_ORIGINS: WEB_URL,
        E2E_SEED_BASE: SEED_BASE,
        // The tests share one address, so the per-address read limit (30 an hour by default)
        // would be reached across tests; a real copy keeps the default.
        READS_PER_HOUR: '100000',
      },
    },
    {
      // The app, built for this API address, served as static files.
      command: `npm run build && npm run preview -- --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: WEB_URL,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { VITE_API_URL: API_URL },
    },
    {
      command:
        `rm -f '${REDIRECT_DB_FILE}' && uv run alembic upgrade head && ` +
        `uv run uvicorn api.main:app --host 127.0.0.1 --port ${REDIRECT_API_PORT}`,
      cwd: '..',
      url: `${REDIRECT_API_URL}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        DATABASE_URL: `sqlite:///${REDIRECT_DB_FILE}`,
        STUDY_CONFIGS: 'web/e2e/fixtures/redirect_demo.yaml',
        CORS_ORIGINS: REDIRECT_WEB_URL,
      },
    },
    {
      command:
        `npx vite build --outDir '${REDIRECT_DIST}' --emptyOutDir && ` +
        `npx vite preview --bypass-lock --outDir '${REDIRECT_DIST}' --host 127.0.0.1 --port ${REDIRECT_WEB_PORT} --strictPort`,
      url: REDIRECT_WEB_URL,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { VITE_API_URL: REDIRECT_API_URL },
    },
  ],
})
