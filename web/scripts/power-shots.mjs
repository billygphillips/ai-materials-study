// Screenshots of the dashboard's Power section at 1440px and 390px, against a running API and
// the built app: a within study, a study with aid arms, a small check, and the tour step.
//   node scripts/power-shots.mjs --base http://127.0.0.1:4276 --out ./screenshots/power
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = { base: 'http://127.0.0.1:4276', out: 'screenshots/power' }
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
}
mkdirSync(options.out, { recursive: true })

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]

const browser = await chromium.launch()
for (const vp of VIEWPORTS) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()
  const shot = async (name) => {
    await page.evaluate(() => document.fonts.ready)
    await page.waitForTimeout(400)
    await page.screenshot({ path: join(options.out, `${name}-${vp.name}.png`), fullPage: true })
  }
  const open = async (study) => {
    await page.goto(`${options.base}/studies/${study}/power`)
    await page.getByRole('heading', { name: 'Power', level: 1 }).waitFor()
    await page.locator('.js-plotly-plot .main-svg').first().waitFor()
  }

  await open('strategy_demo')
  await shot('power-within')
  await open('arms_demo')
  await shot('power-arms')

  // A small check on the within study.
  await open('hints_demo')
  await page.getByLabel('Values of n (separated by commas)').fill('20, 40, 80')
  await page.getByLabel('Simulated studies per n').fill('4')
  await page.getByRole('button', { name: 'Run the check' }).click()
  await page.getByTestId('power-run').waitFor()
  await page.locator('[data-testid="power-run"] .js-plotly-plot .main-svg').first().waitFor()
  await shot('power-check')

  // The tour step on the Power page (?tour=10).
  await page.goto(`${options.base}/studies/strategy_demo/design?tour=10`)
  await page.getByText('Guided tour · step 10 of 11').waitFor()
  await page.locator('.js-plotly-plot .main-svg').first().waitFor()
  await shot('power-tour')
  await context.close()
}
await browser.close()
