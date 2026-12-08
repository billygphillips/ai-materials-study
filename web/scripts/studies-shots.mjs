// Screenshots of the studies list at 1440px and 390px: demo (real API) and live (API stubbed
// in the browser). Same server set-up as participant-shots.mjs.
//   node scripts/studies-shots.mjs --base http://127.0.0.1:4177 --out ./screenshots/studies
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://127.0.0.1:4177', out: 'screenshots/studies' }
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
}
mkdirSync(options.out, { recursive: true })

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]
const study = {
  study_id: 'example_live',
  title: 'Example',
  research_question: 'Does a human-written hint help people solve anagrams?',
  design: 'between',
  conditions: [
    { name: 'a', aided: true, aid_source: 'human', label: 'Human-written hint' },
    { name: 'b', aided: false, aid_source: 'none', label: 'No aid' },
  ],
  mode: 'live',
  sessions: { human: 42, human_demo: 0, bot: 0, llm_agent: 0 },
}

const browser = await chromium.launch()
for (const vp of VIEWPORTS) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()
  await page.goto(options.base)
  await page.locator('table.studies').waitFor()
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: join(options.out, `demo-${vp.name}.png`), fullPage: true })

  await page.route('**/api/about', (r) =>
    r.fulfill({
      json: {
        version: '0.1.0',
        mode: 'live',
        data_policy: 'Live copy.',
        source_url: 'https://github.com/billygphillips/ai-materials-study',
        engine_commit: 'abc',
      },
    }),
  )
  await page.route('**/api/studies', (r) =>
    r.request().headers()['x-researcher-token'] === 'ok'
      ? r.fulfill({ json: { studies: [study] } })
      : r.fulfill({ status: 401, json: { detail: 'A researcher token is needed.' } }),
  )
  await page.goto(options.base)
  await page.getByText('This is a study server').waitFor()
  await page.screenshot({ path: join(options.out, `live-neutral-${vp.name}.png`), fullPage: true })
  await page.getByRole('button', { name: 'Researcher access' }).click()
  await page.getByLabel('Researcher token').fill('nope')
  await page.getByRole('button', { name: 'Show studies' }).click()
  await page.getByRole('alert').waitFor()
  await page.screenshot({ path: join(options.out, `live-token-${vp.name}.png`), fullPage: true })
  await page.getByLabel('Researcher token').fill('ok')
  await page.getByRole('button', { name: 'Show studies' }).click()
  await page.locator('table.studies').waitFor()
  await page.screenshot({ path: join(options.out, `live-list-${vp.name}.png`), fullPage: true })
  await context.close()
}
await browser.close()
