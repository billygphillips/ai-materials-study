// Screenshots for the two walkthrough pages in the docs site ("Using the study dashboard" and
// "What participants see"). It writes small JPEG files into docs-site/static/img/walkthroughs/,
// so the pictures can be retaken after a change to the screens. Run it against a LOCAL API and
// the built app with the demo studies (never the live site: it starts sessions and presses
// Generate). From the repo root, for example:
//   DATABASE_URL=sqlite:////tmp/shots.db uv run alembic upgrade head
//   DATABASE_URL=sqlite:////tmp/shots.db CORS_ORIGINS=http://127.0.0.1:4371 \
//     STUDY_CONFIGS=config/strategy_demo.yaml,config/hints_demo.yaml,config/arms_demo.yaml \
//     uv run uvicorn web.e2e.seeded_app:app --port 8871 &
//   cd web && VITE_API_URL=http://127.0.0.1:8871 npm run build
//   npm run preview -- --host 127.0.0.1 --port 4371 &
//   node scripts/docs-shots.mjs --base http://127.0.0.1:4371
// (The seeded app is used only so the sessions repeat from run to run; the real one works too.
// The API loads the shared demo dataset itself when it starts, which the Data section needs.)
import { execFileSync } from 'node:child_process'
import { mkdirSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://127.0.0.1:4371', out: '../docs-site/static/img/walkthroughs' }
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
}
if (!/^https?:\/\/(127\.0\.0\.1|localhost)[:/]/.test(options.base)) {
  throw new Error('Only a local API and app: this script starts sessions and generates data.')
}
const dashDir = join(options.out, 'dashboard')
const partDir = join(options.out, 'participant')
mkdirSync(dashDir, { recursive: true })
mkdirSync(partDir, { recursive: true })

const QUALITY = 72
const MAX_HEIGHT = 1500 // taller pages are cut here so the files stay small
const DESKTOP = { width: 1100, height: 800 }
const NARROW = { width: 760, height: 800 } // participant pages are one narrow column
const PHONE = { width: 390, height: 844 }

async function shot(page, dir, name) {
  await page.evaluate(() => document.fonts.ready)
  const height = await page.evaluate(() => document.documentElement.scrollHeight)
  const width = page.viewportSize().width
  await page.screenshot({
    path: join(dir, `${name}.jpg`),
    type: 'jpeg',
    quality: QUALITY,
    fullPage: true,
    // A page taller than MAX_HEIGHT is cut there.
    ...(height > MAX_HEIGHT ? { clip: { x: 0, y: 0, width, height: MAX_HEIGHT } } : {}),
  })
  console.log(join(dir, `${name}.jpg`))
}

const browser = await chromium.launch()

// ------------------------------------------------------------------ the dashboard
async function dashboard(size, suffix, study, sections) {
  const context = await browser.newContext({ viewport: size })
  const page = await context.newPage()
  const url = (section) => `${options.base}/studies/${study}/${section}`
  const open = async (section) => {
    await page.goto(url(section))
    await page.getByRole('heading', { level: 1 }).waitFor()
    // The tour opens by itself on a first visit to Design or Results; close it for these.
    const end = page.getByRole('button', { name: 'End tour' })
    if (await end.isVisible().catch(() => false)) await end.click()
    await page.waitForTimeout(500)
  }
  for (const section of sections) {
    await open(section)
    if (section === 'results') {
      await page.getByRole('button', { name: 'Generate' }).click()
      await page.locator('table.results').first().waitFor()
      await page.locator('.js-plotly-plot .main-svg').first().waitFor()
      await page.waitForTimeout(800)
    }
    if (section === 'power') await page.locator('.js-plotly-plot .main-svg').first().waitFor()
    await shot(page, dashDir, `${study === 'strategy_demo' ? '' : `${study}-`}${section}${suffix}`)
  }
  await context.close()
}

await dashboard(DESKTOP, '', 'strategy_demo', [
  'setup',
  'design',
  'results',
  'data',
  'power',
  'export',
])
await dashboard(DESKTOP, '', 'arms_demo', ['design', 'data'])
await dashboard(PHONE, '-phone', 'strategy_demo', ['design'])

// The tour on the Data step.
{
  const context = await browser.newContext({ viewport: DESKTOP })
  const page = await context.newPage()
  await page.goto(`${options.base}/studies/strategy_demo/data?tour=9`)
  await page.getByText('Guided tour · step 9 of 11').waitFor()
  await page.locator('table.results').first().waitFor()
  await page.waitForTimeout(500)
  await shot(page, dashDir, 'tour-data')
  await context.close()
}

// ------------------------------------------------------------------ the participant session
// The comprehension answer keys come from the demo config (the page never has them).
const KEYS = JSON.parse(
  execFileSync(
    'uv',
    [
      'run',
      'python',
      '-c',
      'import json\nfrom engine.config import load_config\nprint(json.dumps({q.id: q.answer for q in load_config("config/strategy_demo.yaml")[0].flow.comprehension_check.questions}))',
    ],
    { cwd: '../', encoding: 'utf8' },
  ),
)
const stepOf = (page) => page.locator('main').getAttribute('data-step')
const position = (page) =>
  page.locator('main').evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`)

async function answer(page) {
  const step = await stepOf(page)
  if (step === 'practice' || step === 'item') {
    await page.getByRole('radio').first().check()
    await page.locator('#scratch').fill('Worked it through line by line.')
    await page.getByRole('button', { name: 'Submit answer' }).click()
  } else if (step === 'comprehension') {
    for (const [id, a] of Object.entries(KEYS)) {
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
async function next(page) {
  const before = await position(page)
  await answer(page)
  await page.waitForFunction((b) => {
    const m = document.querySelector('main')
    return `${m.dataset.step}:${m.dataset.revision}` !== b
  }, before)
}
const unique = () => `docs-${Date.now()}-${Math.floor(Math.random() * 1e6)}`

async function session(size, suffix, wanted) {
  const context = await browser.newContext({ viewport: size })
  const page = await context.newPage()
  await page.goto(`${options.base}/s/strategy_demo?participant_id=${unique()}`)
  if (wanted.has('entry')) await shot(page, partDir, `entry${suffix}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await page.locator('main[data-step="consent"]').waitFor()
  const taken = new Set()
  for (let guard = 0; guard < 150; guard += 1) {
    const step = await stepOf(page)
    const aided =
      step === 'item' ? ((await page.locator('.aidbox').count()) > 0 ? 'aided' : 'plain') : ''
    const label = step === 'item' ? `item-${aided}` : step
    if (!taken.has(label)) {
      taken.add(label)
      if (wanted.has(label)) {
        if (step === 'practice' || step === 'item') {
          // As a participant would leave it just before sending: an answer and some working.
          await page.getByRole('radio').first().check()
          await page.locator('#scratch').fill('The second clue rules out the first option.')
        }
        if (step === 'comprehension') {
          for (const [id, a] of Object.entries(KEYS)) {
            await page.locator(`input[name="q-${id}"][value="${a}"]`).check()
          }
        }
        if (step === 'recall' || step === 'final') {
          await page
            .locator('#free-text')
            .fill('I read each puzzle carefully and checked my answer.')
        }
        await shot(page, partDir, `${label}${suffix}`)
      }
    }
    if (step === 'complete') break
    await next(page)
    // The screen right after a practice answer shows the feedback (local to the page).
    if (taken.has('practice') && !taken.has('practice_feedback')) {
      const fb = await stepOf(page)
      if (fb === 'practice_feedback') {
        taken.add('practice_feedback')
        if (wanted.has('practice_feedback')) await shot(page, partDir, `practice_feedback${suffix}`)
      }
    }
  }
  await context.close()
}

const ALL = new Set([
  'entry',
  'consent',
  'instructions',
  'practice',
  'practice_feedback',
  'comprehension',
  'aid',
  'example',
  'item-aided',
  'item-plain',
  'recall',
  'feedback',
  'final',
  'complete',
])
await session(NARROW, '', ALL)
await session(PHONE, '-phone', new Set(['item-aided', 'complete']))

// Explain mode, on the first puzzle.
{
  const context = await browser.newContext({ viewport: NARROW })
  const page = await context.newPage()
  await page.goto(`${options.base}/s/strategy_demo?participant_id=${unique()}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await page.locator('main[data-step="consent"]').waitFor()
  while ((await stepOf(page)) !== 'item') await next(page)
  await page.getByText('Explain mode').first().click()
  await page.getByRole('heading', { name: 'What this step is for' }).waitFor()
  await page.waitForTimeout(500)
  await shot(page, partDir, 'explain')
  await context.close()
}
await browser.close()

// A reminder of how much was written.
let total = 0
for (const dir of [dashDir, partDir]) {
  for (const f of readdirSync(dir)) total += statSync(join(dir, f)).size
}
console.log(`total ${(total / 1024).toFixed(0)} KiB`)
