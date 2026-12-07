// Screenshots of given routes at 1440px and 390px, for checking UI against the style guide.
//
//   npm run build && npm run preview &        (or `npm run dev`)
//   npm run screenshots -- --out ./shots / /s/strategy_demo
//
// Options:
//   --base URL     where the app runs (default http://localhost:4173, the `vite preview` port)
//   --out DIR      where the PNGs go (default ./screenshots, git-ignored)
//   --mock MODE    demo | live | none (default none). With demo or live, calls to the API are
//                  answered with small fake responses, so screens can be shot without a server.
//                  The fake session has the shape of the real one and carries no answer keys.
//   --start        on a /s/... route, fill in a participant id and press Begin first
// Everything else is a route to shoot. Each shot also reports a horizontal scroll and any
// request to a host other than the app's own (the app must make no third-party requests).
// The exit code is 1 if any shot had a problem.
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://localhost:4173', out: 'screenshots', mock: 'none', start: false }
const routes = []
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
  else if (args[i] === '--mock') options.mock = args[(i += 1)]
  else if (args[i] === '--start') options.start = true
  else routes.push(args[i])
}
if (routes.length === 0) routes.push('/')

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]

function fakeState(mode) {
  return {
    kind: 'consent',
    revision: 0,
    status: 'in_progress',
    mode,
    is_demo: mode === 'demo',
    explain_mode: mode === 'demo',
    title: 'Solving short reasoning puzzles',
    text: 'This is the first step of a fake session used for screenshots.',
  }
}

async function installMock(context, mode) {
  await context.route('**/api/**', (route) => {
    const url = new URL(route.request().url())
    const json = (status, body) =>
      route.fulfill({
        status,
        contentType: 'application/json',
        headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' },
        body: JSON.stringify(body),
      })
    if (route.request().method() === 'OPTIONS') return json(204, {})
    if (url.pathname === '/api/instance') return json(200, { mode, version: '0.1.0' })
    if (url.pathname.endsWith('/sessions')) {
      return json(200, { token: 'fake-token', revision: 0, state: fakeState(mode) })
    }
    if (url.pathname === '/api/session') return json(200, { revision: 0, state: fakeState(mode) })
    return json(404, { detail: 'not found' })
  })
}

mkdirSync(options.out, { recursive: true })
const browser = await chromium.launch()
const appHost = new URL(options.base).host
let problems = 0

for (const route of routes) {
  for (const viewport of VIEWPORTS) {
    const context = await browser.newContext({
      viewport: { width: viewport.width, height: viewport.height },
    })
    if (options.mock !== 'none') await installMock(context, options.mock)
    const page = await context.newPage()
    const foreign = new Set()
    page.on('request', (request) => {
      const url = new URL(request.url())
      // Calls to the API (another host, under /api) are expected; anything else is not.
      if (
        url.protocol.startsWith('http') &&
        url.host !== appHost &&
        !url.pathname.startsWith('/api')
      ) {
        foreign.add(url.host)
      }
    })
    await page.goto(options.base + route)
    if (options.start && route.startsWith('/s/')) {
      await page.getByLabel('Participant id').fill('preview-1')
      await page.getByRole('button', { name: 'Begin' }).click()
      await page.getByRole('heading', { level: 1, name: /Step:/ }).waitFor()
    }
    await page.waitForLoadState('networkidle')
    await page.evaluate(() => document.fonts.ready)
    const slug = route.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '') || 'root'
    const file = join(options.out, `${slug}${options.start ? '-started' : ''}-${viewport.name}.png`)
    await page.screenshot({ path: file, fullPage: true })
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    const notes = []
    if (overflow > 0) notes.push(`horizontal scroll of ${overflow}px`)
    if (foreign.size) notes.push(`third-party hosts: ${[...foreign].join(', ')}`)
    if (notes.length) problems += 1
    console.log(`${file}${notes.length ? `  PROBLEM: ${notes.join('; ')}` : ''}`)
    await context.close()
  }
}
await browser.close()
if (problems) process.exitCode = 1
