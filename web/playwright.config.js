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
        `uv run uvicorn api.main:app --no-access-log --host 127.0.0.1 --port ${API_PORT}`,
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
  ],
})
