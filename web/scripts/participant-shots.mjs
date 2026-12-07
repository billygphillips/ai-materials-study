// Screenshots of the participant screens from real sessions, at 1440px and 390px.
//
// It needs the API and the built app running, as `npm run e2e` starts them. For example, from
// the repo root:
//   DATABASE_URL=sqlite:////tmp/shots.db uv run alembic upgrade head
//   DATABASE_URL=sqlite:////tmp/shots.db CORS_ORIGINS=http://127.0.0.1:4176 \
//     STUDY_CONFIGS=config/strategy_demo.yaml,config/hints_demo.yaml \
//     uv run uvicorn api.main:app --port 8766 &
//   cd web && VITE_API_URL=http://127.0.0.1:8766 npm run build
//   npm run preview -- --host 127.0.0.1 --port 4176 &
//   node scripts/participant-shots.mjs --base http://127.0.0.1:4176 --out ./screenshots/participant
//
// It saves the first screen of every kind it meets in the strategy study, an item with and
// without the strategy box, the submit states (waiting, ready, sending, failed), a failed
// comprehension attempt, the screened-out screen, and a puzzle from the hints study.
import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://127.0.0.1:4176', out: 'screenshots/participant' }
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
}
mkdirSync(options.out, { recursive: true })

// The comprehension answer keys, read from the demo configs (the page never has them).
const KEYS = JSON.parse(
  execFileSync(
    'uv',
    [
      'run',
      'python',
      '-c',
      'import json\nfrom engine.config import load_config\nprint(json.dumps({n: {q.id: q.answer for q in load_config(f"config/{n}.yaml")[0].flow.comprehension_check.questions} for n in ("strategy_demo", "hints_demo")}))',
    ],
    { cwd: '../', encoding: 'utf8' },
  ),
)

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]
const stepOf = (page) => page.locator('main').getAttribute('data-step')
const position = (page) =>
  page.locator('main').evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`)
const unique = (p) => `${p}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`
let problems = 0

async function shoot(page, vp, name) {
  await page.evaluate(() => document.fonts.ready)
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  if (overflow > 0) {
    problems += 1
    console.log(`PROBLEM ${name}-${vp.name}: horizontal scroll of ${overflow}px`)
  }
  const file = join(options.out, `${name}-${vp.name}.png`)
  await page.screenshot({ path: file, fullPage: true })
  console.log(file)
}

async function answer(page, study) {
  const step = await stepOf(page)
  if (step === 'practice' || step === 'item') {
    await page.getByRole('radio').first().check()
    await page.locator('#scratch').fill('Worked it through line by line.')
    await page.getByRole('button', { name: 'Submit answer' }).click()
  } else if (step === 'comprehension') {
    for (const [id, a] of Object.entries(KEYS[study])) {
      await page.locator(`input[name="q-${id}"][value="${a}"]`).check()
    }
    await page.getByRole('button', { name: 'Continue' }).click()
  } else if (step === 'recall' || step === 'final') {
    await page.locator('#free-text').fill('I read each puzzle carefully and checked my answer.')
    await page.getByRole('button', { name: 'Continue' }).click()
  } else {
    await page.getByRole('button', { name: 'Continue' }).click()
  }
}

async function next(page, study) {
  const before = await position(page)
  await answer(page, study)
  await page.waitForFunction(
    (b) =>
      `${document.querySelector('main').dataset.step}:${document.querySelector('main').dataset.revision}` !==
      b,
    before,
  )
}

async function open(browser, vp, study) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()
  await page.goto(`${options.base}/s/${study}?participant_id=${unique('shot')}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await page.locator('main[data-step="consent"]').waitFor()
  return { context, page }
}

const browser = await chromium.launch()
for (const vp of VIEWPORTS) {
  // The strategy study, start to finish.
  {
    const { context, page } = await open(browser, vp, 'strategy_demo')
    const taken = new Set()
    let statesDone = false
    for (let guard = 0; guard < 150; guard += 1) {
      const step = await stepOf(page)
      const aided =
        step === 'item' ? ((await page.locator('.aidbox').count()) > 0 ? 'aided' : 'plain') : ''
      const label = step === 'item' ? `item-${aided}` : step
      if (!taken.has(label)) {
        taken.add(label)
        await shoot(page, vp, `strategy-${label}`)
      }
      if (step === 'item' && !statesDone) {
        statesDone = true
        await shoot(page, vp, 'submit-1-waiting')
        await page.getByRole('radio').nth(1).check()
        await shoot(page, vp, 'submit-2-ready')
        // Sending: hold the request for a moment.
        let mode = 'slow'
        await page.route('**/api/session/advance', async (route) => {
          if (mode === 'slow') {
            await new Promise((r) => setTimeout(r, 2500))
            await route.continue()
          } else if (mode === 'fail') {
            await route.abort('connectionfailed')
          } else {
            await route.continue()
          }
        })
        await page.getByRole('button', { name: 'Submit answer' }).click()
        await page.getByRole('button', { name: 'Sending…' }).waitFor()
        await shoot(page, vp, 'submit-3-sending')
        await page
          .locator('main[data-step]:not([data-step="item"])')
          .waitFor({ timeout: 10000 })
          .catch(() => {})
        mode = 'pass'
        await page.unroute('**/api/session/advance')
        continue
      }
      if (step === 'complete') break
      if (step === 'comprehension' && !taken.has('comprehension-failed')) {
        taken.add('comprehension-failed')
        for (const [id, a] of Object.entries(KEYS.strategy_demo)) {
          await page.locator(`input[name="q-${id}"]:not([value="${a}"])`).first().check()
        }
        await shoot(page, vp, 'strategy-comprehension-filled')
        const before = await position(page)
        await page.getByRole('button', { name: 'Continue' }).click()
        await page.waitForFunction(
          (b) =>
            `${document.querySelector('main').dataset.step}:${document.querySelector('main').dataset.revision}` !==
            b,
          before,
        )
        await shoot(page, vp, 'strategy-comprehension-failed')
      }
      await next(page, 'strategy_demo')
    }
    await context.close()
  }

  // A failed send on a real item (a second session, so the first can finish).
  {
    const { context, page } = await open(browser, vp, 'strategy_demo')
    while ((await stepOf(page)) !== 'item') await next(page, 'strategy_demo')
    await page.getByRole('radio').first().check()
    await page.route('**/api/session/advance', (route) => route.abort('connectionfailed'))
    await page.getByRole('button', { name: 'Submit answer' }).click()
    await page.getByRole('alert').waitFor({ timeout: 15000 })
    await shoot(page, vp, 'submit-4-failed')
    await context.close()
  }

  // Failing the check twice.
  {
    const { context, page } = await open(browser, vp, 'strategy_demo')
    while ((await stepOf(page)) !== 'comprehension') await next(page, 'strategy_demo')
    for (let attempt = 0; attempt < 2; attempt += 1) {
      for (const [id, a] of Object.entries(KEYS.strategy_demo)) {
        await page.locator(`input[name="q-${id}"]:not([value="${a}"])`).first().check()
      }
      await page.getByRole('button', { name: 'Continue' }).click()
      await page.waitForTimeout(600)
    }
    await page.locator('main[data-step="screened_out"]').waitFor()
    await shoot(page, vp, 'screened-out')
    await context.close()
  }

  // The hints study: one puzzle in each group (the group depends on who starts when).
  const hintTaken = new Set()
  for (let attempt = 0; attempt < 4 && hintTaken.size < 2; attempt += 1) {
    const { context, page } = await open(browser, vp, 'hints_demo')
    while ((await stepOf(page)) !== 'item') await next(page, 'hints_demo')
    const aided = (await page.locator('.aidbox').count()) > 0 ? 'hint' : 'plain'
    if (!hintTaken.has(aided)) {
      hintTaken.add(aided)
      await shoot(page, vp, `hints-item-${aided}`)
    }
    await context.close()
  }
}
await browser.close()
if (problems) process.exitCode = 1
