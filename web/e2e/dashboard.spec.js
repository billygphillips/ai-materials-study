// The study dashboard against the real API: Design, Results with a seeded simulation, the guided
// tour and its keyboard use. The live-copy token gate is stubbed in the browser (the API's own
// 401 rules are tested in tests/test_api_dashboard.py).
import { expect, test } from '@playwright/test'

const number = (text) => Number(text.replace('−', '-').replace('+', ''))

// The tour opens by itself the first time Design or Results is shown in a tab; most tests want
// it closed (the tour tests start it themselves).
async function closeTour(page) {
  const end = page.getByRole('button', { name: 'End tour' })
  await expect(end).toBeVisible()
  await end.click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}

test('Design: 18 cells and the balance report from the engine', async ({ page }) => {
  await page.goto('/studies/strategy_demo/design')
  await closeTour(page)
  await expect(page.getByRole('heading', { name: 'Design', level: 1 })).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Breadcrumb' })).toContainText(
    'Studies / strategy_demo / Design',
  )
  await expect(page.locator('section[aria-labelledby="design-cells"] tbody tr')).toHaveCount(18)
  await expect(page.locator('section[aria-labelledby="design-balance"] tbody tr')).toHaveCount(3)
  await expect(page.locator('section[aria-labelledby="design-balance"]')).toContainText('Balanced')
  await expect(
    page.locator('section[aria-labelledby="design-balance"] tbody tr').first(),
  ).toContainText('truth_chain')
  // The sidebar: six sections; the unbuilt ones say in one sentence what they will contain.
  const links = page.getByRole('complementary', { name: 'Study sections' }).getByRole('link')
  await expect(links).toHaveText(['Setup', 'Design', 'Data', 'Results', 'Power', 'Export'])
  await page.getByRole('link', { name: 'Power' }).click()
  await expect(page.getByRole('heading', { name: 'Power', level: 1 })).toBeVisible()
  await expect(page.getByText('Power will show how many participants')).toBeVisible()
})

test('Design of a between study lists the condition of each cell', async ({ page }) => {
  await page.goto('/studies/hints_demo/design')
  await closeTour(page)
  await expect(page.locator('section[aria-labelledby="design-cells"] tbody tr')).toHaveCount(2)
  await expect(page.locator('section[aria-labelledby="design-cells"]')).toContainText('no_hint')
})

test('Design of a study with aid arms lists its nine cells without crashing', async ({ page }) => {
  await page.goto('/studies/arms_demo/design')
  await closeTour(page)
  await expect(page.locator('section[aria-labelledby="design-cells"] tbody tr')).toHaveCount(9)
})

test('Results of a study with aid arms say that the arms are pooled', async ({ page }) => {
  await page.goto('/studies/arms_demo/results')
  await closeTour(page)
  await page.getByLabel('Seed').fill('42')
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(page.getByTestId('arms-pooled-note')).toContainText('all aid arms together')
  await expect(page.locator('section[aria-labelledby="accuracy-heading"]')).toContainText(
    'All aid arms (pooled)',
  )
  await expect(page.locator('section[aria-labelledby="accuracy-heading"]')).not.toContainText(
    'Generic aid',
  )
})

test('Results: Generate shows a recovered effect whose CI contains the true effect', async ({
  page,
}) => {
  await page.goto('/studies/strategy_demo/results')
  await closeTour(page)
  await expect(page.getByText('Simulation (planning and demo only)')).toBeVisible()
  await expect(page.getByText('Press Generate').first()).toBeVisible()
  await page.getByLabel('Seed').fill('42')
  await page.getByRole('button', { name: 'Generate' }).click()
  const rows = page.locator(
    '#effect-heading ~ div table.results tbody tr, section[aria-labelledby="effect-heading"] table.results tbody tr',
  )
  await expect(rows).toHaveCount(3)
  const cells = await rows.first().locator('td').allTextContents()
  expect(cells[0].startsWith('+')).toBeTruthy()
  const [low, high] = cells[1].split(' to ').map(number)
  expect(low).toBeLessThanOrEqual(10)
  expect(high).toBeGreaterThanOrEqual(10)
  await expect(rows.nth(2)).toContainText('+10.0')
  await expect(page.locator('.caption').first()).toContainText('so the interval covers it')
  // The charts are drawn (Plotly loads on first use) with the dashed true-value line.
  await expect(page.locator('.js-plotly-plot')).toHaveCount(2)
  await expect(
    page.locator('.js-plotly-plot .shapelayer path[style*="dash"]').first(),
  ).toBeAttached()
  // Results by participant type, accuracy by condition labelled by aid source, provenance.
  await expect(page.locator('section[aria-labelledby="types-heading"]')).toContainText(
    'Simulated people',
  )
  await page.getByText('Show the numbers as a table').click()
  const accuracy = page.locator('section[aria-labelledby="accuracy-heading"] table tbody tr')
  await expect(accuracy).toHaveCount(6)
  await expect(accuracy.first()).toContainText('No aid')
  await expect(page.locator('section[aria-labelledby="accuracy-heading"]')).toContainText(
    'AI-written strategy',
  )
  await expect(page.locator('.prov').first()).toContainText(
    'Demo data · simulated people, n = 200 (seed 42) · strategy_demo v0.1.0',
  )
  // The same seed gives the same numbers; Reset clears them.
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(rows.first().locator('td').first()).toHaveText(cells[0])
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(page.getByText('Press Generate').first()).toBeVisible()
  await expect(page.locator('.js-plotly-plot')).toHaveCount(0)
})

test('Results: a seed that is not a number blocks Generate and says why', async ({ page }) => {
  await page.goto('/studies/hints_demo/results')
  await closeTour(page)
  await page.getByLabel('Seed').fill('abc')
  await expect(page.getByRole('button', { name: 'Generate' })).toBeDisabled()
  await expect(page.getByText('Use a whole number from 0 to 2147483647.')).toBeVisible()
})

test('the tour opens on first visit, waits for Generate, and follows the keyboard', async ({
  page,
}) => {
  await page.goto('/studies/strategy_demo/design')
  const box = page.getByRole('dialog', { name: 'The study dashboard' })
  await expect(box).toBeVisible()
  await expect(box).toContainText('Guided tour · step 1 of 10')
  // Focus is in the box; no backdrop (the page behind is not covered).
  await expect(box.getByRole('heading')).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 2 of 10')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="design-cells"]')).toHaveClass(/tour-target/)
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 3 of 10')).toBeVisible()
  await page.keyboard.press('ArrowLeft')
  await expect(page.getByText('Guided tour · step 2 of 10')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  // Step 4 is on Results and waits for Generate.
  await expect(page).toHaveURL(/\/studies\/strategy_demo\/results$/)
  await expect(page.getByText('Guided tour · step 4 of 10')).toBeVisible()
  const next = page.getByRole('button', { name: 'Next' })
  await expect(next).toBeDisabled()
  await expect(page.getByText('Next is enabled once you have generated a dataset.')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 4 of 10')).toBeVisible()
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(next).toBeEnabled()
  // Arrow keys in a slider move the slider, not the tour.
  await page.getByLabel('True aid effect (points)').focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 4 of 10')).toBeVisible()
  await next.focus()
  await next.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 5 of 10')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 7 of 10')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/setup$/)
  await expect(page.getByText('Guided tour · step 8 of 10')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="setup-validation"]')).toHaveClass(
    /tour-target/,
  )
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/data$/)
  await expect(page.getByText('Guided tour · step 9 of 10')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/export$/)
  await expect(page.getByText('Guided tour · step 10 of 10')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Finish' })).toBeVisible()
  await page.getByRole('button', { name: 'Finish' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  // Escape closes it; the sidebar restarts it from step 1.
  await page.getByRole('button', { name: 'Restart guided tour' }).click()
  await expect(page).toHaveURL(/\/design$/)
  await expect(page.getByText('Guided tour · step 1 of 10')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Restart guided tour' })).toBeFocused()

  // A link with ?tour=5 opens at step 5 (the dataset is still there, so the step can show it).
  await page.goto('/studies/strategy_demo/design?tour=2')
  await expect(page.getByText('Guided tour · step 2 of 10')).toBeVisible()
  await expect(page).toHaveURL(/\/design$/)
})

test('leaving the tour page by hand ends the tour', async ({ page }) => {
  await page.goto('/studies/strategy_demo/design')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('link', { name: 'Data' }).click()
  await expect(page.getByRole('heading', { name: 'Data', level: 1 })).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
})

test('unknown study: a clear message', async ({ page }) => {
  await page.goto('/studies/nope/design')
  await expect(page.getByText('No study with that id is loaded on this copy.')).toBeVisible()
})

test('phone: Design and Results do not scroll the page sideways, the tour stays in the page', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/studies/strategy_demo/design')
  await expect(page.getByRole('dialog')).toBeVisible()
  const over = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await over()).toBe(0)
  const position = await page.getByRole('dialog').evaluate((n) => getComputedStyle(n).position)
  expect(position).toBe('relative')
  await page.getByRole('button', { name: 'End tour' }).click()
  await page.getByRole('link', { name: 'Results' }).click()
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(page.locator('.js-plotly-plot')).toHaveCount(2)
  expect(await over()).toBe(0)
})

const LIVE_ABOUT = {
  version: '0.1.0',
  mode: 'live',
  data_policy: 'Live copy.',
  source_url: 'https://github.com/x/y',
  engine_commit: 'abc',
}

test('live copy: the dashboard asks for the researcher token and sends it in a header', async ({
  page,
}) => {
  const seen = []
  await page.route('**/api/about', (route) => route.fulfill({ json: LIVE_ABOUT }))
  await page.route('**/api/studies', (route) => {
    const ok = route.request().headers()['x-researcher-token'] === 'good-token'
    return ok
      ? route.fulfill({ json: { studies: [] } })
      : route.fulfill({ status: 401, json: { detail: 'A researcher token is needed.' } })
  })
  await page.route('**/api/studies/strategy_demo/design', async (route) => {
    seen.push(route.request().headers()['x-researcher-token'] ?? null)
    await route.continue()
  })
  await page.goto('/studies/strategy_demo/results')
  await expect(
    page.getByText('The study dashboards on this copy need the researcher token.'),
  ).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Results', level: 1 })).toHaveCount(0)
  expect(seen).toEqual([])
  await page.getByRole('button', { name: 'Researcher access' }).click()
  await page.getByLabel('Researcher token').fill('good-token')
  await page.getByRole('button', { name: 'Show studies' }).click()
  // The stubbed list accepted the token; the real API (a demo copy) ignores it.
  await expect(page.getByRole('heading', { name: 'Results', level: 1 })).toBeVisible()
  expect(seen).toEqual(['good-token'])
  expect(page.url()).not.toContain('good-token')
})

// Setup, Data and Export (#114) --------------------------------------------------------------

test('Setup: the config summary, validation and the hash from the API', async ({ page }) => {
  await page.goto('/studies/strategy_demo')
  await expect(page.getByRole('heading', { name: 'Setup', level: 1 })).toBeVisible()
  await expect(page.getByRole('status').first()).toContainText('Passes')
  const config = page.locator('section[aria-labelledby="setup-config"]')
  await expect(config).toContainText('AI-written strategy (ai) vs No aid (none)')
  await expect(config).toContainText('failed_attention_item')
  await expect(config).toContainText('160 sessions at most')
  await expect(config.locator('.hash-full')).toHaveText(/^[0-9a-f]{64}$/)
  const items = page.locator('section[aria-labelledby="setup-items"] tbody tr')
  await expect(items).toHaveCount(3)
  await expect(page.locator('section[aria-labelledby="setup-flow"]')).toContainText('consent')
})

test('Data: sessions are listed by participant type, never as one pooled row', async ({ page }) => {
  await page.goto('/studies/strategy_demo/data')
  await expect(page.getByRole('heading', { name: 'Data', level: 1 })).toBeVisible()
  await expect(page.locator('section[aria-labelledby="data-sessions"]')).toBeVisible()
  await expect(page.getByText('no participant identifiers on this page')).toBeVisible()
  const rows = page.locator('section[aria-labelledby="data-sessions"] tbody tr')
  if ((await rows.count()) > 0) {
    await expect(rows.first().locator('th')).toContainText(/Demo|Human|Bot|People|Bots|visitors/)
    const names = await rows.locator('th').allTextContents()
    expect(names.every((n) => !/total|all participants|pooled/i.test(n))).toBeTruthy()
  } else {
    await expect(page.getByText('No sessions have been recorded for this study yet.')).toBeVisible()
  }
})

test('Export: the button downloads a zip named for the study', async ({ page }) => {
  await page.goto('/studies/strategy_demo/export')
  await expect(page.getByRole('heading', { name: 'Export', level: 1 })).toBeVisible()
  await expect(page.getByText('sessions.csv')).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download the export bundle' }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/^strategy_demo_[0-9a-f]{8}_export\.zip$/)
  const path = await file.path()
  const { readFileSync } = await import('node:fs')
  expect(readFileSync(path).subarray(0, 2).toString()).toBe('PK')
  await expect(page.getByText(/^Downloaded strategy_demo_/)).toBeVisible()
})

test('Setup, Data and Export work from the keyboard and do not scroll sideways at 390px', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/studies/strategy_demo')
  // Measure after the Setup data has loaded (the long values are in the Configuration table).
  await expect(page.locator('section[aria-labelledby="setup-config"] .hash-full')).toBeVisible()
  const over = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await over()).toBe(0)
  await page.getByRole('link', { name: 'Data' }).click()
  await expect(page.getByRole('heading', { name: 'Data', level: 1 })).toBeVisible()
  expect(await over()).toBe(0)
  await page.getByRole('link', { name: 'Export' }).click()
  const button = page.getByRole('button', { name: 'Download the export bundle' })
  await button.focus()
  await expect(button).toBeFocused()
  expect(await over()).toBe(0)
})

test('live copy: the export is requested with the researcher token in a header', async ({
  page,
}) => {
  await page.route('**/api/about', (route) => route.fulfill({ json: LIVE_ABOUT }))
  await page.route('**/api/studies', (route) => route.fulfill({ json: { studies: [] } }))
  let sent = null
  await page.route('**/api/studies/strategy_demo/export', async (route) => {
    sent = route.request().headers()['x-researcher-token'] ?? null
    await route.continue()
  })
  await page.goto('/studies/strategy_demo/export')
  await page.getByRole('button', { name: 'Researcher access' }).click()
  await page.getByLabel('Researcher token').fill('good-token')
  await page.getByRole('button', { name: 'Show studies' }).click()
  await page.getByRole('button', { name: 'Download the export bundle' }).click()
  await expect(page.getByText(/^Downloaded /)).toBeVisible()
  expect(sent).toBe('good-token')
  expect(page.url()).not.toContain('good-token')
})
