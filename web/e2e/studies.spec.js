// The start page: the list of studies. Demo mode runs against the real API (the demo studies).
// Live mode stubs the two API calls in the browser (the launch guard makes a real live study
// heavy to set up; the server's own 401 rules are tested in the API tests).
import { expect, test } from '@playwright/test'

test('demo copy: the table lists the demo studies with their counts', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Studies', level: 1 })).toBeVisible()
  await expect(page.getByText('This is a demo copy.')).toBeVisible()
  const rows = page.locator('table.studies tbody tr')
  await expect(rows).toHaveCount(3)
  await expect(rows.filter({ hasText: 'arms_demo' })).toContainText('Within-subjects')
  await expect(rows.filter({ hasText: 'arms_demo' })).toContainText('No aid')
  await expect(rows.filter({ hasText: 'strategy_demo' })).toContainText('Within-subjects')
  await expect(rows.filter({ hasText: 'hints_demo' })).toContainText('Between-subjects')
  await expect(rows.filter({ hasText: 'strategy_demo' })).toContainText('vs No aid')
  await expect(rows.filter({ hasText: 'strategy_demo' })).toContainText('Demo')

  // Starting a preview session adds one to the count.
  const row = rows.filter({ hasText: 'hints_demo' })
  await row.getByRole('link', { name: /Preview hints_demo/ }).click()
  await expect(page).toHaveURL(/\/s\/hints_demo$/)
  await page.getByLabel('Participant id').fill(`list-${Date.now()}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
  await page.goto('/')
  await expect(
    page.locator('table.studies tbody tr').filter({ hasText: 'hints_demo' }),
  ).toContainText(/\d+ (demo visitor sessions?|people)/)

  await page
    .locator('table.studies tbody tr')
    .filter({ hasText: 'strategy_demo' })
    .getByRole('link', { name: /Open dashboard/ })
    .click()
  await expect(page).toHaveURL(/\/studies\/strategy_demo\/setup$/)
})

test('demo copy on a phone: rows become cards without side scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.locator('table.studies tbody tr')).toHaveCount(3)
  const over = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(over).toBe(0)
})

const LIVE_STUDY = {
  study_id: 'real_study',
  title: 'A study',
  research_question: '<b>Does it help?</b>',
  design: 'between',
  conditions: [
    { name: 'a', aided: true, aid_source: 'human', label: 'Human-written hint' },
    { name: 'b', aided: false, aid_source: 'none', label: 'No aid' },
  ],
  mode: 'live',
  sessions: { human: 12, human_demo: 0, bot: 0, llm_agent: 0 },
}

async function stubLive(page, seenHeaders) {
  await page.route('**/api/about', (route) =>
    route.fulfill({
      json: {
        version: '0.1.0',
        mode: 'live',
        data_policy: 'Live copy.',
        source_url: 'https://github.com/x/y',
        engine_commit: 'abc',
      },
    }),
  )
  await page.route('**/api/studies', (route) => {
    const token = route.request().headers()['x-researcher-token']
    seenHeaders.push(token ?? null)
    if (token === 'good-token') return route.fulfill({ json: { studies: [LIVE_STUDY] } })
    return route.fulfill({ status: 401, json: { detail: 'A researcher token is needed.' } })
  })
}

test('live copy: a neutral sentence, then the token prompt, a 401, and the list', async ({
  page,
}) => {
  const seen = []
  await stubLive(page, seen)
  await page.goto('/')
  await expect(page.getByText('This is a study server.')).toBeVisible()
  // The bar is bare: the name only, no docs or GitHub links, no demo wording.
  await expect(page.getByRole('link', { name: 'Documentation' })).toHaveCount(0)
  await expect(page.getByText('Experiment template')).toHaveCount(0)
  await expect(page.locator('table.studies')).toHaveCount(0)
  expect(seen).toEqual([]) // no token, so the list is not even requested
  await expect(page.getByText('This is a demo copy.')).toHaveCount(0)

  await page.getByRole('button', { name: 'Researcher access' }).click()
  await page.getByLabel('Researcher token').fill('wrong')
  await page.getByRole('button', { name: 'Show studies' }).click()
  await expect(page.getByRole('alert')).toContainText('not accepted')
  await expect(page.locator('table.studies')).toHaveCount(0)

  await page.getByLabel('Researcher token').fill('good-token')
  await page.getByRole('button', { name: 'Show studies' }).click()
  const row = page.locator('table.studies tbody tr')
  await expect(row).toHaveCount(1)
  // Study text is shown literally, not as markup.
  await expect(row).toContainText('<b>Does it help?</b>')
  await expect(row).toContainText('12 people')
  await expect(row).toContainText('Live')

  // The token is sent only in the header, never in the URL, and not kept across a reload.
  expect(page.url()).not.toContain('good-token')
  expect(
    await page.evaluate(() => JSON.stringify({ ...sessionStorage, ...localStorage })),
  ).not.toContain('good-token')
  await page.reload()
  await expect(page.getByText('This is a study server.')).toBeVisible()
})
