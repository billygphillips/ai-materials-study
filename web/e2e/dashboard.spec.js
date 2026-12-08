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
  // The tour hands focus back to the page in a timer after it closes; wait for that, or it can
  // take the focus from a control the test has just focused.
  await expect(page.locator('#main')).toBeFocused()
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
  // The sidebar: six sections, all built.
  const links = page.getByRole('complementary', { name: 'Study sections' }).getByRole('link')
  await expect(links).toHaveText(['Setup', 'Design', 'Data', 'Results', 'Power', 'Export'])
  await page.getByRole('link', { name: 'Power' }).click()
  await expect(page.getByRole('heading', { name: 'Power', level: 1 })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Power by number of sessions' })).toBeVisible()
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

test('Design of a study with aid arms shows the arms, the rotation and the planned comparisons', async ({
  page,
}) => {
  await page.goto('/studies/arms_demo/design')
  await closeTour(page)
  const arms = page.getByTestId('arms-table')
  await expect(arms.locator('tbody tr')).toHaveCount(3)
  await expect(arms).toContainText('ai_strategy')
  await expect(arms).toContainText('AI-written aid')
  await expect(arms).toContainText('Tip') // what participants see it called
  await expect(page.getByTestId('comparisons').locator('li')).toHaveCount(3)
  await expect(page.getByTestId('comparisons')).toContainText('ai_strategy vs generic_tip')
  // Each cell says which arm each block uses (not an aided / unaided pair).
  const cells = page.locator('section[aria-labelledby="design-cells"]')
  await expect(cells.locator('tbody tr')).toHaveCount(9)
  await expect(cells.getByRole('columnheader', { name: 'Arm of each block' })).toBeVisible()
  await expect(cells.locator('tbody tr').first()).toContainText('no_aid')
  // The balance report counts arms by task type and by block position.
  const balance = page.locator('section[aria-labelledby="design-balance"]')
  await expect(balance.locator('table')).toHaveCount(2)
  await expect(balance).toContainText('Balanced: every arm appears equally often')
})

test('Setup of a study with aid arms lists each arm with its source and label', async ({
  page,
}) => {
  await page.goto('/studies/arms_demo/setup')
  const arms = page.getByTestId('arms-table')
  await expect(arms.locator('tbody tr')).toHaveCount(3)
  await expect(arms.locator('tbody tr').nth(1)).toContainText('generic')
  await expect(arms.locator('tbody tr').nth(2)).toContainText('no aid shown')
  await expect(page.getByTestId('comparisons')).toContainText('generic_tip vs no_aid')
})

test('the studies list names the arms and their declared sources', async ({ page }) => {
  await page.goto('/')
  await expect(
    page.locator('table.studies tbody tr').filter({ hasText: 'arms_demo' }),
  ).toContainText('ai strategy (AI), generic tip (generic), no aid')
})

test('Results of a study with aid arms: a true effect per arm, each comparison with its Holm decision', async ({
  page,
}) => {
  await page.goto('/studies/arms_demo/results')
  await closeTour(page)
  // One slider per aid arm (no aid is 0 by definition); they work from the keyboard.
  const ai = page.getByLabel('True effect of ai strategy (points)')
  const generic = page.getByLabel('True effect of generic tip (points)')
  await expect(page.getByLabel('True effect of no aid (points)')).toHaveCount(0)
  await ai.focus()
  await expect(ai).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(page.locator('output[for="sim-effect-ai_strategy"]')).toHaveText('+13')
  await generic.fill('0')
  await page.getByLabel('Seed').fill('42')
  await page.getByRole('button', { name: 'Generate' }).click()
  const results = page.locator('section[aria-labelledby="effect-heading"]')
  await expect(results).toContainText('not adjusted for the number of comparisons')
  const rows = page.getByTestId('arms-comparisons').locator('tbody tr')
  await expect(rows).toHaveCount(3)
  await expect(rows.nth(0)).toContainText('ai strategy vs no aid')
  await expect(rows.nth(2)).toContainText('ai strategy vs generic tip')
  for (const column of ['95% CI (unadjusted)', 'Holm-adjusted p', 'Decision']) {
    await expect(results.getByRole('columnheader', { name: column })).toBeVisible()
  }
  // A difference of 13 points among 200 people is found; the zero one is not.
  await expect(rows.nth(0)).toContainText('Significant (Holm)')
  await expect(rows.nth(1)).toContainText('Not significant (Holm)')
  // The comparison table fits at 1440px: its scroll box does not scroll.
  expect(
    await page
      .getByTestId('arms-comparisons')
      .evaluate((t) => t.parentElement.scrollWidth - t.parentElement.clientWidth),
  ).toBe(0)
  // Both charts are drawn; nothing is pooled as "aided".
  await expect(page.locator('.js-plotly-plot')).toHaveCount(2)
  await expect(page.locator('main')).not.toContainText('All aid arms')
  const types = page.locator('section[aria-labelledby="types-heading"]')
  await expect(types).toContainText('Simulated people')
  await expect(types.locator('tbody tr')).toHaveCount(3)
  const accuracy = page.locator('section[aria-labelledby="accuracy-heading"]')
  await accuracy.getByText('Show the numbers as a table').click()
  await expect(accuracy.locator('table tbody tr')).toHaveCount(3)
  await expect(accuracy.locator('table tbody tr').nth(2)).toContainText('no_aid')
  // The same seed and effects give the same numbers.
  const first = await rows.nth(0).locator('td').allTextContents()
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(rows.nth(0).locator('td').nth(1)).toHaveText(first[1])
})

test('Data of a study with aid arms lists the arms and never pools them', async ({ page }) => {
  await page.goto('/studies/arms_demo/data')
  await expect(page.getByTestId('arms-table').locator('tbody tr')).toHaveCount(3)
  await expect(
    page.getByRole('heading', { name: 'Accuracy by arm, from recorded sessions' }),
  ).toBeVisible()
  await expect(page.locator('main')).not.toContainText('Accuracy by condition')
})

test('Export of a study with aid arms says what the arm fields are', async ({ page }) => {
  await page.goto('/studies/arms_demo/export')
  await expect(page.locator('main')).toContainText('arm_by_task')
  await expect(page.locator('main')).toContainText('Holm')
})

test('phone: the arm pages do not scroll sideways, and the arm charts have short distinct labels', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const over = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  for (const section of ['setup', 'design', 'data']) {
    await page.goto(`/studies/arms_demo/${section}`)
    await expect(page.getByTestId('arms-table')).toBeVisible()
    expect(await over()).toBe(0)
  }
  await page.goto('/studies/arms_demo/results')
  await expect(page.getByRole('button', { name: 'Generate' })).toBeVisible()
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(page.locator('.js-plotly-plot')).toHaveCount(2)
  expect(await over()).toBe(0)
  // The comparison table is stacked: its box does not scroll sideways and each cell carries its label.
  const comparisons = page.getByTestId('arms-comparisons')
  await expect(comparisons).toBeVisible()
  expect(await comparisons.locator('xpath=..').evaluate((n) => n.scrollWidth - n.clientWidth)).toBe(
    0,
  )
  const labelled = await comparisons
    .locator('tbody td')
    .evaluateAll((cells) => cells.map((c) => c.getAttribute('data-label')))
  expect(labelled.length).toBeGreaterThan(0)
  expect(labelled.every((label) => label && label.length > 0)).toBe(true)
  expect(new Set(labelled).size).toBe(5)
  await expect(comparisons.locator('tbody tr').first().locator('td').first()).toHaveCSS(
    'display',
    'flex',
  )
  // The chart labels are the arms' short names, two lines for a comparison, all different.
  const labels = await page
    .locator('.js-plotly-plot')
    .nth(1)
    .locator('.yaxislayer-above .ytick text')
    .allTextContents()
  expect(new Set(labels).size).toBe(labels.length)
  expect(labels.join('|')).toContain('ai strategy')
  // Each plot fits inside the screen (no sideways scroll box needed).
  for (const index of [0, 1]) {
    const box = await page
      .locator('.chart')
      .nth(index)
      .evaluate((n) => n.scrollWidth - n.clientWidth)
    expect(box).toBe(0)
  }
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
  await expect(box).toContainText('Guided tour · step 1 of 11')
  // Focus is in the box; no backdrop (the page behind is not covered).
  await expect(box.getByRole('heading')).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 2 of 11')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="design-cells"]')).toHaveClass(/tour-target/)
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 3 of 11')).toBeVisible()
  await page.keyboard.press('ArrowLeft')
  await expect(page.getByText('Guided tour · step 2 of 11')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  // Step 4 is on Results and waits for Generate.
  await expect(page).toHaveURL(/\/studies\/strategy_demo\/results$/)
  await expect(page.getByText('Guided tour · step 4 of 11')).toBeVisible()
  const next = page.getByRole('button', { name: 'Next' })
  await expect(next).toBeDisabled()
  await expect(page.getByText('Next is enabled once you have generated a dataset.')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 4 of 11')).toBeVisible()
  await page.getByRole('button', { name: 'Generate' }).click()
  await expect(next).toBeEnabled()
  // Arrow keys in a slider move the slider, not the tour.
  await page.getByLabel('True aid effect (points)').focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 4 of 11')).toBeVisible()
  await next.focus()
  await next.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 5 of 11')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('Guided tour · step 7 of 11')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/setup$/)
  await expect(page.getByText('Guided tour · step 8 of 11')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="setup-validation"]')).toHaveClass(
    /tour-target/,
  )
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/data$/)
  await expect(page.getByText('Guided tour · step 9 of 11')).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/power$/)
  await expect(page.getByText('Guided tour · step 10 of 11')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="power-curve"]')).toHaveClass(/tour-target/)
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/\/export$/)
  await expect(page.getByText('Guided tour · step 11 of 11')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Finish' })).toBeVisible()
  await page.getByRole('button', { name: 'Finish' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  // Escape closes it; the sidebar restarts it from step 1.
  await page.getByRole('button', { name: 'Restart guided tour' }).click()
  await expect(page).toHaveURL(/\/design$/)
  await expect(page.getByText('Guided tour · step 1 of 11')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Restart guided tour' })).toBeFocused()

  // A link with ?tour=5 opens at step 5 (the dataset is still there, so the step can show it).
  await page.goto('/studies/strategy_demo/design?tour=2')
  await expect(page.getByText('Guided tour · step 2 of 11')).toBeVisible()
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

// Power (#115) -----------------------------------------------------------------------------------

const REDIRECT_WEB = `http://127.0.0.1:${Number(process.env.E2E_WEB_PORT ?? 4175) + 1}`

test('Power: the stored curve, the planned n, the assumptions and the command', async ({
  page,
}) => {
  await page.goto('/studies/strategy_demo/power')
  await expect(page.getByRole('heading', { name: 'Power', level: 1 })).toBeVisible()
  const curve = page.locator('section[aria-labelledby="power-curve"]')
  // Drawn (Plotly loads on first use) with the dashed planned-n line, and a text alternative.
  await expect(curve.locator('.js-plotly-plot')).toHaveCount(1)
  await expect(
    curve.locator('.js-plotly-plot .shapelayer path[style*="dash"]').first(),
  ).toBeAttached()
  await expect(curve.locator('.chart')).toHaveAttribute('aria-label', /planned n is 160/)
  const sentences = page.getByTestId('power-sentences')
  await expect(sentences).toContainText('At the planned n of 160, power for aid vs no aid is 81.2%')
  await expect(sentences).toContainText('95% interval')
  await expect(sentences).toContainText('500 simulated studies')
  await expect(sentences).toContainText(
    'smallest n on this curve whose estimated power reaches 80% is 160',
  )
  await curve.getByText('Show the numbers as a table').click()
  await expect(curve.locator('tbody tr').filter({ hasText: '(planned n)' })).toContainText('81.2%')
  const assumptions = page.locator('section[aria-labelledby="power-assumptions"]')
  await expect(assumptions).toContainText('+10 points')
  await expect(assumptions).toContainText(
    '5% inattentive, 3% too fast, 5% who quit, 2% undeclared bots',
  )
  await expect(assumptions).toContainText('Simulated studies per n')
  await expect(assumptions).toContainText('analysis/power_results/strategy_demo_power.csv')
  const command = page.locator('pre.command')
  await expect(command).toContainText(
    'python -m cli power config/strategy_demo.yaml --effect-pp 10',
  )
})

test('Power: a study with aid arms shows each comparison and marks the smallest', async ({
  page,
}) => {
  await page.goto('/studies/arms_demo/power')
  const table = page.getByTestId('contrasts')
  await expect(table.locator('tbody tr')).toHaveCount(3)
  const first = table.locator('tbody tr').first()
  await expect(first).toContainText('ai_strategy vs generic_tip')
  await expect(first).toContainText('Smallest declared contrast')
  await expect(first).toContainText('81.7%')
  await expect(table.locator('tbody tr').nth(1)).toContainText('234 or fewer')
  await expect(table.locator('tbody tr').nth(2)).toContainText('not reached')
  await expect(page.getByTestId('power-sentences')).toContainText('2400 simulated studies')
  await expect(page.locator('section[aria-labelledby="power-assumptions"]')).toContainText(
    'ai_strategy +12, generic_tip +4; no aid is 0 points',
  )
  await expect(page.locator('section[aria-labelledby="power-assumptions"]')).toContainText(
    '1 to 4 (600 simulated studies each)',
  )
  await expect(page.locator('section[aria-labelledby="power-curve"] .js-plotly-plot')).toHaveCount(
    1,
  )
})

test('Power: the small check runs from the keyboard and shows its own intervals', async ({
  page,
}) => {
  await page.goto('/studies/hints_demo/power')
  await page.getByLabel('True aid effect (points)').fill('10')
  await page.getByLabel('Values of n (separated by commas)').fill('20, 30')
  await expect(page.getByLabel('Simulated studies per n')).toHaveValue('12')
  await page.getByLabel('Simulated studies per n').fill('2')
  // A bad value is named and nothing is sent.
  await page.getByLabel('Seed').fill('abc')
  await page.getByRole('button', { name: 'Run the check' }).click()
  await expect(page.getByText('Use a whole number from 0 to 2147483647.')).toBeVisible()
  await expect(page.getByTestId('power-run')).toHaveCount(0)
  await page.getByLabel('Seed').fill('3')
  await page.getByLabel('Seed').press('Enter')
  const result = page.getByTestId('power-run')
  await expect(result).toContainText('Result of the small check')
  await expect(result).not.toContainText('smallest n')
  await expect(result).toContainText('The planned n comes from the stored curve')
  await expect(result).toContainText('Only 2 simulated studies per n: this curve is rough')
  await expect(result.locator('.js-plotly-plot')).toHaveCount(1)
  await expect(result.locator('table.kv')).toContainText('Simulated studies per n')
})

test('Power: a study with no stored curve says so and still offers the check', async ({ page }) => {
  await page.goto(`${REDIRECT_WEB}/studies/redirect_demo/power`)
  await expect(page.getByText('This study has no stored power curve.')).toBeVisible()
  await expect(page.locator('section[aria-labelledby="power-assumptions"]')).toHaveCount(0)
  await page.getByLabel('Values of n (separated by commas)').fill('20, 40')
  await page.getByLabel('Simulated studies per n').fill('1')
  await page.getByRole('button', { name: 'Run the check' }).click()
  await expect(page.getByTestId('power-run')).toContainText('Result of the small check')
})

test('Power at 390px: nothing scrolls the page sideways, the command scrolls on its own', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const over = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  for (const study of ['strategy_demo', 'arms_demo']) {
    await page.goto(`/studies/${study}/power`)
    await expect(
      page.locator('section[aria-labelledby="power-curve"] .js-plotly-plot'),
    ).toHaveCount(1)
    await expect(page.locator('pre.command')).toBeVisible()
    expect(await over()).toBe(0)
  }
  // The long command is reachable with the keyboard.
  await page.locator('pre.command').focus()
  await expect(page.locator('pre.command')).toBeFocused()
})

// #130: ?tour=N must open at step N from any section, in a browser with no stored tour state,
// and again after a reload. Each step gets a fresh context (so sessionStorage is empty).
const TOUR_STEP_COUNT = 11
const SECTIONS = ['setup', 'design', 'data', 'results', 'power', 'export']
const EMPTY_DATA = {
  sessions: [],
  config_hashes: ['abcdef123456'],
  config_hash: 'abcdef123456',
  version: '1',
  study_id: 'strategy_demo',
  data: 'demo',
  accuracy: [],
  mode: 'demo',
  unreadable: 0,
  reasons: [],
  arms: [],
  comparisons: [],
  arm_accuracy: [],
}
const blockedStorage = {
  'working storage': null,
  'storage that throws on read and write': () => {
    const refuse = () => {
      throw new Error('blocked')
    }
    Storage.prototype.getItem = refuse
    Storage.prototype.setItem = refuse
  },
  'storage that cannot even be reached': () => {
    Object.defineProperty(window, 'sessionStorage', {
      get() {
        throw new Error('blocked')
      },
    })
  },
}
for (const [kind, init] of Object.entries(blockedStorage)) {
  const sections = init ? ['design', 'setup', 'results'] : SECTIONS
  for (const section of sections) {
    for (let n = 1; n <= TOUR_STEP_COUNT; n += 1) {
      test(`?tour=${n} from /${section} opens at step ${n} with ${kind}`, async ({
        browser,
      }, testInfo) => {
        // A fresh context each time, so nothing is stored from an earlier visit.
        const context = await browser.newContext({ baseURL: testInfo.project.use.baseURL })
        if (init) await context.addInitScript(init)
        // The Data route allows 30 reads an hour per address, and step 9 shows that page in
        // many of these tests, so it is answered here with an empty dataset.
        await context.route('**/api/studies/*/data', (route) => route.fulfill({ json: EMPTY_DATA }))
        const page = await context.newPage()
        const label = `Guided tour · step ${n} of ${TOUR_STEP_COUNT}`
        await page.goto(`/studies/strategy_demo/${section}?tour=${n}`)
        await expect(page.getByText(label)).toBeVisible()
        await expect(page).not.toHaveURL(/tour=/)
        // The same link again opens the same step.
        await page.goto(`/studies/strategy_demo/${section}?tour=${n}`)
        await expect(page.getByText(label)).toBeVisible()
        // With working storage a plain reload does not reopen the tour (it has been seen). With
        // blocked storage nothing remembers that, so Design and Results may open it: not checked.
        if (!init) {
          await page.reload()
          await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
          await expect(page.getByRole('dialog')).toHaveCount(0)
        }
        await context.close()
      })
    }
  }
}

test('the tour opens by itself on the first visit only, and not again after End tour', async ({
  browser,
}, testInfo) => {
  const context = await browser.newContext({ baseURL: testInfo.project.use.baseURL })
  const page = await context.newPage()
  await page.goto('/studies/strategy_demo/results')
  await expect(page.getByText('Guided tour · step 4 of 11')).toBeVisible()
  await page.getByRole('button', { name: 'End tour' }).click()
  // Already seen in this tab: Design does not open it again, a reload neither.
  await page.goto('/studies/strategy_demo/design')
  await expect(page.getByRole('heading', { name: 'Design', level: 1 })).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Design', level: 1 })).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await context.close()
})

test('with sessionStorage unreachable the studies list and a participant session still work', async ({
  browser,
}, testInfo) => {
  const context = await browser.newContext({ baseURL: testInfo.project.use.baseURL })
  await context.addInitScript(blockedStorage['storage that cannot even be reached'])
  const page = await context.newPage()
  await page.goto('/')
  await expect(page.locator('table.studies tbody tr')).toHaveCount(3)
  await page.goto('/s/hints_demo')
  await page.getByLabel('Participant id').fill(`blocked-${Date.now()}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
  await context.close()
})

// #137: the Data step of the tour shows whether or not the Data read worked.
for (const [status, message] of [
  [429, /too many data requests from your connection in the last hour/],
  [500, /The data could not be loaded/],
]) {
  test(`the tour shows the Data step when the Data route answers ${status}, and moves on`, async ({
    browser,
  }, testInfo) => {
    const context = await browser.newContext({ baseURL: testInfo.project.use.baseURL })
    await context.route('**/api/studies/*/data', (route) =>
      route.fulfill({ status, json: { detail: 'stubbed' } }),
    )
    const page = await context.newPage()
    await page.goto('/studies/strategy_demo/data?tour=9')
    await expect(page.getByText('Guided tour · step 9 of 11')).toBeVisible()
    await expect(page.getByRole('alert')).toHaveText(message)
    await expect(page.locator('section[aria-labelledby="data-sessions"]')).toHaveCount(0)
    await page.getByRole('button', { name: 'Back' }).click()
    await expect(page.getByText('Guided tour · step 8 of 11')).toBeVisible()
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByRole('button', { name: 'Next' }).click()
    await expect(page.getByText('Guided tour · step 10 of 11')).toBeVisible()
    await context.close()
  })
}
