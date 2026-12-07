// Screenshots of the study dashboard (Setup, Data, Export, Design, Results before and after Generate, the tour
// steps) at 1440px and 390px, against a running API and the built app.
//   node scripts/dashboard-shots.mjs --base http://127.0.0.1:4276 --out ./screenshots/dashboard
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const args = process.argv.slice(2)
const options = {
  base: 'http://127.0.0.1:4276',
  out: 'screenshots/dashboard',
  study: 'strategy_demo',
}
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') options.base = args[(i += 1)]
  else if (args[i] === '--out') options.out = args[(i += 1)]
  else if (args[i] === '--study') options.study = args[(i += 1)]
}
mkdirSync(options.out, { recursive: true })

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '390', width: 390, height: 844 },
]
const url = (section) => `${options.base}/studies/${options.study}/${section}`

const browser = await chromium.launch()
for (const vp of VIEWPORTS) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()
  const shot = async (name, fullPage = true) => {
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: join(options.out, `${name}-${vp.name}.png`), fullPage })
  }
  const waitCharts = async (count) => {
    await page.waitForFunction(
      (n) => document.querySelectorAll('.js-plotly-plot .main-svg').length >= n,
      count * 1,
    )
  }

  // Design, without the tour (it opens by itself once per browser tab; close it for these).
  await page.goto(url('design'))
  await page.getByRole('heading', { name: 'Design', level: 1 }).waitFor()
  await page.getByRole('button', { name: 'End tour' }).click()
  await shot('design')

  // Results before and after Generate.
  await page.getByRole('link', { name: 'Results' }).first().click()
  await page.getByRole('heading', { name: 'Results', level: 1 }).waitFor()
  await shot('results-empty')
  await page.getByRole('button', { name: 'Generate' }).click()
  await page.locator('table.results').first().waitFor()
  await page.locator('.js-plotly-plot').nth(1).waitFor()
  await page.waitForTimeout(500)
  await shot('results')

  // The tour, step by step, from the sidebar link.
  await page.getByRole('button', { name: 'Reset' }).click()
  await page.getByRole('button', { name: 'Restart guided tour' }).click()
  for (let step = 1; step <= 10; step += 1) {
    await page.getByText(`Guided tour · step ${step} of 10`).waitFor()
    if (step === 4) {
      await shot('tour-4-waiting', false)
      await page.getByRole('button', { name: 'Generate' }).click()
      await page.locator('table.results').first().waitFor()
      await page.waitForTimeout(500)
    }
    await shot(`tour-${step}`, false)
    if (step < 10) await page.getByRole('button', { name: 'Next' }).click()
  }
  await page.getByRole('button', { name: 'Finish' }).click()

  // Setup, Data and Export (the tour is closed).
  for (const section of ['setup', 'data', 'export']) {
    await page.getByRole('link', { name: section[0].toUpperCase() + section.slice(1) }).click()
    await page.getByRole('heading', { level: 1 }).waitFor()
    await page.waitForTimeout(400)
    await shot(section)
  }
  await context.close()
}
await browser.close()
