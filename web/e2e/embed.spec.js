// Embeddable mode: ids from the link, the completion code, the redirect, a missing id, and a
// study framed by another origin. Real browser, real API.
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

// Ports as in playwright.config.js
const API_PORT = Number(process.env.E2E_API_PORT ?? 8765)
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 4175)
const WEB = `http://127.0.0.1:${WEB_PORT}`
const API = `http://127.0.0.1:${API_PORT}`
const REDIRECT_WEB = `http://127.0.0.1:${WEB_PORT + 1}`
// Where redirect_demo.yaml sends participants. Nothing listens there: the test answers for it.
const DONE = 'http://localhost/e2e-done'
const EMBEDDER = 'http://embedder.test'
const CODE = /^[A-Z0-9]+-[A-Z2-7]{5}-[A-Z2-7]{5}$/

// The comprehension answers are the study's answer keys; the page never has them, so read
// them from the config files (as session.spec.js does).
const KEYS = JSON.parse(
  execFileSync(
    'uv',
    [
      'run',
      'python',
      '-c',
      `
import json
from engine.config import load_config
out = {}
for name, path in (("strategy_demo", "config/strategy_demo.yaml"), ("redirect_demo", "web/e2e/fixtures/redirect_demo.yaml")):
    config, _ = load_config(path)
    out[name] = {q.id: q.answer for q in config.flow.comprehension_check.questions}
print(json.dumps(out))
`,
    ],
    { cwd: '..', encoding: 'utf8' },
  ),
)

const uniqueId = (prefix) => `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`

// Answers every screen until the last one. `root` is a page or a frame locator.
async function finish(root, study) {
  for (let guard = 0; guard < 150; guard += 1) {
    const main = root.locator('main')
    const step = await main.getAttribute('data-step')
    if (step === 'complete') return
    const before = await main.evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`)
    if (step === 'practice' || step === 'item') {
      await root.getByRole('radio').first().check()
      await root.getByRole('button', { name: 'Submit answer' }).click()
    } else if (step === 'comprehension') {
      for (const [id, answer] of Object.entries(KEYS[study])) {
        await root.locator(`input[name="q-${id}"][value="${answer}"]`).check()
      }
      await root.getByRole('button', { name: 'Continue' }).click()
    } else if (step === 'recall' || step === 'final') {
      await root.locator('#free-text').fill('I read each puzzle carefully.')
      await root.getByRole('button', { name: 'Continue' }).click()
    } else {
      await root.getByRole('button', { name: 'Continue' }).click()
    }
    await expect
      .poll(() => main.evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`), {
        timeout: 15_000,
      })
      .not.toBe(before)
  }
  throw new Error('the session did not finish')
}

function recordStarts(page) {
  const starts = []
  page.on('request', (request) => {
    if (request.url().endsWith('/sessions') && request.method() === 'POST') {
      starts.push(request.postDataJSON())
    }
  })
  return starts
}

async function noSideScroll(page) {
  const over = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(over).toBe(0)
}

test('ids from the link start the session, and the code is shown at the end', async ({ page }) => {
  const starts = recordStarts(page)
  const pid = uniqueId('PID')
  await page.goto(
    `${WEB}/s/strategy_demo?participant_id=${pid}&experiment_id=EXP-7&study_key=KEY-1`,
  )
  // The id comes from the link: there is no box to type it in.
  await expect(page.getByText(`Your participant id is ${pid}.`)).toBeVisible()
  await expect(page.getByLabel('Participant id')).toHaveCount(0)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
  expect(starts).toEqual([{ participant_id: pid, experiment_id: 'EXP-7', study_key: 'KEY-1' }])

  await finish(page, 'strategy_demo')
  await expect(page.getByRole('heading', { name: 'Thank you' })).toBeVisible()
  const code = page.getByTestId('completion-code')
  await expect(code).toHaveText(CODE)
  await expect(code).toContainText('DEMO-')
  await expect(page.getByTestId('redirect-link')).toHaveCount(0)
  await noSideScroll(page)

  // The same code after a reload (resume), and the participant stays on the code screen.
  const shown = await code.innerText()
  await page.reload()
  await expect(page.getByTestId('completion-code')).toHaveText(shown)
})

test('the link may name its parameters differently and omit the experiment id', async ({
  page,
}) => {
  // Not the redirect study: it has its own parameter names. This checks the default names
  // are used when the experiment id is missing: the study id stands in.
  const starts = recordStarts(page)
  await page.goto(`${WEB}/s/hints_demo?participant_id=${uniqueId('PID')}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
  expect(starts[0].experiment_id).toBe('hints_demo')
  expect(starts[0].study_key).toBeUndefined()
})

test('redirect variant: the code is shown, then the page goes on with the code added', async ({
  page,
}) => {
  const starts = recordStarts(page)
  const pid = uniqueId('PRO')
  // This study renamed its parameters (PROLIFIC_PID, STUDY_ID); the default names are ignored.
  await page.goto(`${REDIRECT_WEB}/s/redirect_demo?PROLIFIC_PID=${pid}&STUDY_ID=ST-9`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
  expect(starts).toEqual([{ participant_id: pid, experiment_id: 'ST-9' }])

  await page.route(`${DONE}**`, (route) =>
    route.fulfill({ contentType: 'text/html', body: '<h1>Arrived</h1>' }),
  )
  await finish(page, 'redirect_demo')
  const code = await page.getByTestId('completion-code').innerText()
  expect(code).toMatch(/^RDR-/)
  await expect(page.getByText(/In 5 seconds you will be sent on to localhost\./)).toBeVisible()
  const link = page.getByTestId('redirect-link')
  await expect(link).toHaveAttribute('href', `${DONE}?cc=FIXED&code=${code}`)
  await noSideScroll(page)

  await page.waitForURL(/e2e-done/, { timeout: 15_000 })
  const url = new URL(page.url())
  expect(url.searchParams.get('code')).toBe(code)
  expect(url.searchParams.get('cc')).toBe('FIXED')
  await expect(page.getByRole('heading', { name: 'Arrived' })).toBeVisible()
})

test('a live study with no participant id shows a plain message and no form', async ({ page }) => {
  // The demo servers cannot run a live study (the launch guard refuses fake materials), so
  // the copy's mode is stubbed, as the studies list test does.
  await page.route(`${API}/api/about`, (route) =>
    route.fulfill({
      contentType: 'application/json',
      headers: { 'access-control-allow-origin': '*' },
      body: JSON.stringify({ mode: 'live', version: 'x' }),
    }),
  )
  const starts = recordStarts(page)
  await page.goto(`${WEB}/s/strategy_demo?experiment_id=EXP-7`)
  await expect(page.getByRole('heading', { name: 'Your link is missing something' })).toBeVisible()
  await expect(page.getByText(/does not include your participant id/)).toBeVisible()
  await expect(page.getByRole('textbox')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Begin' })).toHaveCount(0)
  await noSideScroll(page)
  expect(starts).toEqual([])
  // A blank id counts as missing.
  await page.goto(`${WEB}/s/strategy_demo?participant_id=%20%20`)
  await expect(page.getByRole('heading', { name: 'Your link is missing something' })).toBeVisible()
})

test('a demo copy with no id in the link keeps the box to type one', async ({ page }) => {
  await page.goto(`${WEB}/s/strategy_demo`)
  await page.getByLabel('Participant id').fill(uniqueId('typed'))
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
})

test('embedded in an iframe from another origin: the whole study works, no frame-busting', async ({
  page,
}) => {
  // The embedding page is served from a made-up origin; the study frame is the real app on
  // another origin, as with a survey platform.
  const embedPage = readFileSync(new URL('../dev/embed-test.html', import.meta.url), 'utf8')
  await page.route(`${EMBEDDER}/**`, (route) =>
    route.fulfill({ contentType: 'text/html', body: embedPage }),
  )
  const pid = uniqueId('IF')
  const src = `${WEB}/s/strategy_demo?participant_id=${pid}&experiment_id=EXP-1`
  await page.goto(`${EMBEDDER}/dev/embed-test.html?src=${encodeURIComponent(src)}`)
  const frame = page.frameLocator('#study')
  await expect(frame.getByText(`Your participant id is ${pid}.`)).toBeVisible()
  await frame.getByRole('button', { name: 'Begin' }).click()
  await expect(frame.locator('main[data-step="consent"]')).toBeVisible()
  await finish(frame, 'strategy_demo')
  await expect(frame.getByTestId('completion-code')).toHaveText(CODE)
  // Still inside the embedding page: the study did not break out of the frame.
  expect(page.url().startsWith(EMBEDDER)).toBe(true)
  expect(await page.locator('#study').count()).toBe(1)
})

test('the embedding page is not part of the build', async ({ request }) => {
  const response = await request.get(`${WEB}/dev/embed-test.html`)
  // The single-page app answers unknown paths with its own index page, never with the tool.
  expect(await response.text()).not.toContain('Embedding test page')
})
