// Screenshots for embeddable mode at 1440px and 390px: the completion code screen, the
// redirect notice, and the missing-id message.
//
// Needs the API with strategy_demo and the redirect fixture, and the app built for it:
//   STUDY_CONFIGS=config/strategy_demo.yaml,web/e2e/fixtures/redirect_demo.yaml uvicorn ...
//   node scripts/embed-shots.mjs --base http://127.0.0.1:4190 --out ./screenshots/embed
// (the redirect fixture sends people on to http://localhost/e2e-done after five seconds; the
// script holds that request so the notice stays on screen).
import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://127.0.0.1:4190', out: 'screenshots/embed' }
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
}
mkdirSync(options.out, { recursive: true })

const KEYS = JSON.parse(
  execFileSync(
    'uv',
    [
      'run',
      'python',
      '-c',
      'import json\nfrom engine.config import load_config\nprint(json.dumps({n: {q.id: q.answer for q in load_config(p)[0].flow.comprehension_check.questions} for n, p in (("strategy_demo", "config/strategy_demo.yaml"), ("redirect_demo", "web/e2e/fixtures/redirect_demo.yaml"))}))',
    ],
    { cwd: '../', encoding: 'utf8' },
  ),
)
const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]
const unique = (p) => `${p}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`
const pos = (page) =>
  page.locator('main').evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`)
let problems = 0

async function shoot(page, vp, name) {
  await page.evaluate(() => document.fonts.ready)
  const over = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  if (over > 0) {
    problems += 1
    console.log(`PROBLEM ${name}-${vp.name}: horizontal scroll of ${over}px`)
  }
  await page.screenshot({ path: join(options.out, `${name}-${vp.name}.png`), fullPage: true })
  console.log(`saved ${name}-${vp.name}.png`)
}

async function finish(page, study) {
  for (let guard = 0; guard < 150; guard += 1) {
    const step = await page.locator('main').getAttribute('data-step')
    if (step === 'complete') return
    const before = await pos(page)
    if (step === 'practice' || step === 'item') {
      await page.getByRole('radio').first().check()
      await page.getByRole('button', { name: 'Submit answer' }).click()
    } else if (step === 'comprehension') {
      for (const [id, a] of Object.entries(KEYS[study])) {
        await page.locator(`input[name="q-${id}"][value="${a}"]`).check()
      }
      await page.getByRole('button', { name: 'Continue' }).click()
    } else if (step === 'recall' || step === 'final') {
      await page.locator('#free-text').fill('I read each puzzle carefully.')
      await page.getByRole('button', { name: 'Continue' }).click()
    } else {
      await page.getByRole('button', { name: 'Continue' }).click()
    }
    for (let i = 0; i < 150 && (await pos(page)) === before; i += 1) await page.waitForTimeout(100)
  }
}

const browser = await chromium.launch()
for (const vp of VIEWPORTS) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()

  await page.goto(`${options.base}/s/strategy_demo?participant_id=${unique('shot')}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await page.locator('main[data-step="consent"]').waitFor()
  await finish(page, 'strategy_demo')
  await page.getByTestId('completion-code').waitFor()
  await shoot(page, vp, 'completion-code')

  // Hold the redirect target so the notice stays visible.
  await page.route('http://localhost/**', () => {})
  await page.goto(
    `${options.base.replace(/:\d+$/, (m) => `:${Number(m.slice(1)) + 1}`)}/s/redirect_demo?PROLIFIC_PID=${unique('shot')}&STUDY_ID=S1`,
  )
  await page.getByRole('button', { name: 'Begin' }).click()
  await page.locator('main[data-step="consent"]').waitFor()
  await finish(page, 'redirect_demo')
  await page.getByTestId('redirect-link').waitFor()
  await shoot(page, vp, 'redirect-notice')

  // Missing id on a live copy: the copy's mode is stubbed (the demo servers are demos).
  // A new context: the earlier session's token must not be resumed.
  const fresh = await context
    .browser()
    .newContext({ viewport: { width: vp.width, height: vp.height } })
  const missing = await fresh.newPage()
  await missing.route('**/api/about', (route) =>
    route.fulfill({
      contentType: 'application/json',
      headers: { 'access-control-allow-origin': '*' },
      body: JSON.stringify({ mode: 'live', version: 'x' }),
    }),
  )
  await missing.goto(`${options.base}/s/strategy_demo?experiment_id=EXP-7`)
  await missing.getByRole('heading', { name: 'Your link is missing something' }).waitFor()
  await shoot(missing, vp, 'missing-id')
  await fresh.close()
  await context.close()
}
await browser.close()
if (problems > 0) process.exit(1)
