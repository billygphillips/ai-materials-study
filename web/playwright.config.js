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

// E2E_PORT_OFFSET moves every port and database file, so two checkouts can run the tests at
// the same time (for example two agents' worktrees). The default is 0.
const OFFSET = Number(process.env.E2E_PORT_OFFSET ?? 0)
const API_PORT = 8765 + OFFSET
const WEB_PORT = 4175 + OFFSET
const API_URL = `http://127.0.0.1:${API_PORT}`
const WEB_URL = `http://127.0.0.1:${WEB_PORT}`
const DB_FILE = join(tmpdir(), `studyrig-e2e${OFFSET || ''}.db`)

// A second API and site for the redirect variant (embed.spec.js): one study whose config
// redirects at the end and renames the link parameters. It is separate so the studies list
// of the main servers keeps showing just the two demos..
const REDIRECT_API_PORT = 8766 + OFFSET
const REDIRECT_WEB_PORT = 4176 + OFFSET
const REDIRECT_API_URL = `http://127.0.0.1:${REDIRECT_API_PORT}`
const REDIRECT_WEB_URL = `http://127.0.0.1:${REDIRECT_WEB_PORT}`
const REDIRECT_DB_FILE = join(tmpdir(), `studyrig-e2e-redirect${OFFSET || ''}.db`)
const REDIRECT_DIST = join(tmpdir(), `studyrig-e2e-redirect-dist${OFFSET || ''}`)

export default defineConfig({
  testDir: './e2e',
  // One worker: the tests share one API and one database, and each session is a long walk.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 120_000,
  reporter: [['list']],
  use: { baseURL: WEB_URL, trace: 'retain-on-failure' },
  webServer: [
    {
      // The API with both demo studies and a new, empty database.
      command:
        `rm -f '${DB_FILE}' && uv run alembic upgrade head && ` +
        `uv run uvicorn api.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: '..',
      url: `${API_URL}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        DATABASE_URL: `sqlite:///${DB_FILE}`,
        STUDY_CONFIGS: 'config/strategy_demo.yaml,config/hints_demo.yaml',
        CORS_ORIGINS: WEB_URL,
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
