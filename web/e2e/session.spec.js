// A whole session in a real browser, against the real API, in the demo studies; plus the
// behaviours that are hard to see from unit tests: resume, safe retry, events, plain text.
import { execFileSync } from 'node:child_process'
import { expect, test } from '@playwright/test'

// The comprehension answers are the study's own answer keys. The page never has them; this
// test reads them straight from the demo config files, the way a researcher could.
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
for name in ("strategy_demo", "hints_demo", "arms_demo"):
    config, _ = load_config(f"config/{name}.yaml")
    out[name] = {q.id: q.answer for q in config.flow.comprehension_check.questions}
print(json.dumps(out))
`,
    ],
    { cwd: '..', encoding: 'utf8' },
  ),
)

const uniqueId = (prefix) => `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`

async function begin(page, study, participant = uniqueId(study)) {
  await page.goto(`/s/${study}?participant_id=${participant}`)
  await page.getByRole('button', { name: 'Begin' }).click()
  await expect(page.locator('main[data-step="consent"]')).toBeVisible()
}

const stepOf = (page) => page.locator('main').getAttribute('data-step')

// Where the session is: the step kind plus the revision, so a repeat of the same kind counts.
const position = (page) =>
  page.locator('main').evaluate((m) => `${m.dataset.step}:${m.dataset.revision}`)

async function waitForChange(page, before) {
  await expect.poll(() => position(page), { timeout: 15_000 }).not.toBe(before)
}

async function noSideScroll(page) {
  const over = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(over).toBe(0)
}

// Answers the screen that is showing (the first option, the right comprehension answers,
// a short text), without waiting for the next one.
async function answerStep(page, study) {
  const step = await stepOf(page)
  if (step === 'practice' || step === 'item') {
    await page.getByRole('radio').first().check()
    await page.locator('#scratch').fill('some working')
    await page.getByRole('button', { name: 'Submit answer' }).click()
  } else if (step === 'comprehension') {
    for (const [id, answer] of Object.entries(KEYS[study])) {
      await page.locator(`input[name="q-${id}"][value="${answer}"]`).check()
    }
    await page.getByRole('button', { name: 'Continue' }).click()
  } else if (step === 'recall' || step === 'final') {
    await page.locator('#free-text').fill('I read each puzzle carefully.')
    await page.getByRole('button', { name: 'Continue' }).click()
  } else {
    // consent, instructions, aid, example, feedback, and the local practice feedback screen
    await page.getByRole('button', { name: 'Continue' }).click()
  }
}

// Answers screens until `until(step)` is true. Returns how many screens of each kind it saw.
async function walk(page, study, until = () => false) {
  const seen = {}
  const count = (key) => {
    seen[key] = (seen[key] ?? 0) + 1
  }
  for (let guard = 0; guard < 150; guard += 1) {
    const step = await stepOf(page)
    if (until(step)) return seen
    count(step)
    await noSideScroll(page)
    if (step === 'practice' || step === 'item') {
      count(`${step}-${(await page.locator('.aidbox').count()) > 0 ? 'aided' : 'plain'}`)
    }
    if (step === 'complete' || step === 'screened_out') return seen
    const before = await position(page)
    await answerStep(page, study)
    await waitForChange(page, before)
  }
  throw new Error('the session did not finish')
}

// Everything sent to the advance route, to check against what the API accepts.
function recordAdvances(page) {
  const sent = []
  page.on('request', (request) => {
    if (request.url().endsWith('/api/session/advance') && request.method() === 'POST') {
      sent.push(request.postDataJSON())
    }
  })
  return sent
}

test('strategy_demo: a whole session on a desktop screen', async ({ page }) => {
  const sent = recordAdvances(page)
  await begin(page, 'strategy_demo')
  const seen = await walk(page, 'strategy_demo')
  await expect(page.getByRole('heading', { name: 'Thank you' })).toBeVisible()
  // Every kind of screen in this study was shown.
  for (const kind of [
    'consent',
    'instructions',
    'practice',
    'practice_feedback',
    'comprehension',
    'aid',
    'example',
    'item',
    'recall',
    'feedback',
    'final',
    'complete',
  ]) {
    expect(seen[kind], `a ${kind} screen`).toBeGreaterThan(0)
  }
  // Within a person, some puzzles come with the strategy and some without.
  expect(seen['item-aided']).toBeGreaterThan(0)
  expect(seen['item-plain']).toBeGreaterThan(0)
  expect(seen['practice-aided'] ?? 0).toBe(0) // practice never shows an aid
  // Nothing but the fields the API knows; the honeypot on scored items only.
  for (const body of sent) {
    expect(Object.keys(body).sort()).toEqual(['payload', 'revision'])
    for (const key of Object.keys(body.payload)) {
      expect(['option', 'scratch', 'events', 'honeypot', 'answers', 'text', 'consent']).toContain(
        key,
      )
    }
  }
  const answers = sent.filter((b) => 'option' in b.payload)
  expect(answers.filter((b) => b.payload.honeypot === '').length).toBeGreaterThan(0)
  expect(answers.filter((b) => !('honeypot' in b.payload)).length).toBeGreaterThan(0) // practice
})

test('arms_demo: a whole session with three arms, aids shown under one shared label', async ({
  page,
}) => {
  await begin(page, 'arms_demo')
  const seen = await walk(page, 'arms_demo')
  await expect(page.getByRole('heading', { name: 'Thank you' })).toBeVisible()
  expect(seen['item-aided']).toBeGreaterThan(0) // the strategy and the tip
  expect(seen['item-plain']).toBeGreaterThan(0) // the no-aid arm
  expect(seen['example'] ?? 0).toBe(0) // this demo has no worked example
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('hints_demo: a whole session at 390px with no sideways scroll', async ({ page }) => {
    await begin(page, 'hints_demo')
    const seen = await walk(page, 'hints_demo')
    expect(seen.item).toBeGreaterThan(0)
    // A hint is shown with every puzzle or with none, whichever group this person is in.
    expect([0, seen.item]).toContain(seen['item-aided'] ?? 0)
  })

  test('the strategy box starts closed on a phone and opens on tap', async ({ page }) => {
    await begin(page, 'strategy_demo')
    // Walk to an item that comes with a strategy box.
    for (let guard = 0; guard < 80; guard += 1) {
      if ((await stepOf(page)) === 'item' && (await page.locator('.aidbox').count())) break
      const before = await position(page)
      await answerStep(page, 'strategy_demo')
      await waitForChange(page, before)
    }
    const box = page.locator('details.aidbox')
    await expect(box).not.toHaveAttribute('open', '')
    await box.locator('summary').click()
    await expect(box).toHaveAttribute('open', '')
    await noSideScroll(page)
  })
})

test('a reload in the middle of a session resumes at the same step', async ({ page }) => {
  await begin(page, 'strategy_demo')
  await walk(page, 'strategy_demo', (step) => step === 'practice')
  await expect(page.getByRole('heading', { name: 'Practice puzzle 1 of 3' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Practice puzzle 1 of 3' })).toBeVisible()
  await expect(page.getByRole('radio').first()).toBeVisible()
})

test('failing the comprehension check twice ends the session politely', async ({ page }) => {
  await begin(page, 'strategy_demo')
  await walk(page, 'strategy_demo', (step) => step === 'comprehension')
  const chooseWrongAnswers = async () => {
    for (const [id, answer] of Object.entries(KEYS.strategy_demo)) {
      await page.locator(`input[name="q-${id}"]:not([value="${answer}"])`).first().check()
    }
  }
  await expect(page.getByText('You have 2 attempts left.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue' })).toBeDisabled()
  await chooseWrongAnswers()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('You have 1 attempt left.')).toBeVisible()
  await expect(page.getByText(/Not every answer was correct/)).toBeVisible()
  // Which questions were wrong is not shown (this study turns that off).
  await expect(page.getByText('Check this question again.')).toHaveCount(0)
  await chooseWrongAnswers()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('heading', { name: 'Thank you for your time' })).toBeVisible()
  await expect(page.locator('main button')).toHaveCount(0)
})

test('a send that fails is retried with the same answer and counted once', async ({ page }) => {
  await begin(page, 'strategy_demo')
  await walk(page, 'strategy_demo', (step) => step === 'practice')
  const bodies = []
  let failuresLeft = 3 // the app tries three times by itself before it gives up
  await page.route('**/api/session/advance', async (route) => {
    bodies.push(route.request().postData())
    if (failuresLeft > 0) {
      failuresLeft -= 1
      await route.abort('connectionfailed')
    } else {
      await route.continue()
    }
  })
  const submit = page.getByRole('button', { name: 'Submit answer' })
  await expect(submit).toBeDisabled()
  await expect(page.getByText('Choose an answer to continue.')).toBeVisible()
  await page.getByRole('radio').nth(1).check()
  await page.locator('#scratch').fill('first thoughts')
  await submit.click()
  await expect(page.getByRole('button', { name: 'Sending…' })).toBeDisabled()
  await expect(page.getByRole('alert')).toContainText('was not sent', { timeout: 15_000 })
  await expect(submit).toBeEnabled()
  // Something happens in the page between the attempts; the retry must not change.
  await page.evaluate(() => window.dispatchEvent(new Event('blur')))
  await submit.click()
  await expect(page.locator('main[data-step="practice_feedback"]')).toBeVisible()
  expect(bodies).toHaveLength(4)
  expect(new Set(bodies).size).toBe(1)
})

test('events and the honeypot are sent as the study asks', async ({ page }) => {
  const sent = recordAdvances(page)
  await begin(page, 'strategy_demo')
  await walk(page, 'strategy_demo', (step) => step === 'item')
  await page.evaluate(() => {
    document.dispatchEvent(new Event('paste'))
    document.dispatchEvent(new Event('copy'))
    window.dispatchEvent(new Event('blur'))
  })
  await page.getByRole('radio').first().check()
  await page.getByRole('button', { name: 'Submit answer' }).click()
  await expect.poll(() => sent.length).toBeGreaterThan(0)
  const last = sent[sent.length - 1].payload
  expect(last.events.map((e) => e.kind)).toEqual(['paste', 'copy', 'blur'])
  for (const event of last.events) expect(event.at).toMatch(/Z$/)
  expect(last.honeypot).toBe('')
})

// Fake API answers, for what a real study would need a special config to show.
async function fakeApi(page, { state, onAdvance, explainRequests, explainRoute }) {
  const json = (route, status, body) =>
    route.fulfill({
      status,
      contentType: 'application/json',
      headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' },
      body: JSON.stringify(body),
    })
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (route.request().method() === 'OPTIONS') return json(route, 204, {})
    if (url.pathname === '/api/about') return json(route, 200, { mode: 'live', version: 'x' })
    if (url.pathname === '/api/session')
      return json(route, 200, { revision: state.revision, state })
    if (url.pathname === '/api/session/explain') {
      explainRequests?.push(route.request().headers())
      if (explainRoute) return explainRoute(route, json)
      return json(route, 403, { detail: 'explain mode is not available in this study' })
    }
    if (url.pathname === '/api/session/advance') return onAdvance(route, json)
    return json(route, 404, { detail: 'not found' })
  })
  await page.addInitScript(() => sessionStorage.setItem('studyrig.token.fake', 'tok'))
}

const baseState = {
  kind: 'instructions',
  revision: 3,
  status: 'in_progress',
  mode: 'live',
  is_demo: false,
  explain_mode: false,
  title: 'Neutral title',
}

test('study text with markup is shown literally and never runs', async ({ page }) => {
  const hostile =
    '<script>window.pwned = 1</script><b>bold?</b> <img src=x onerror="window.pwned=2">'
  await fakeApi(page, { state: { ...baseState, text: `${hostile}\n\nSecond paragraph.` } })
  await page.goto('/s/fake')
  await expect(page.getByText(hostile)).toBeVisible()
  await expect(page.getByText('Second paragraph.')).toBeVisible()
  expect(await page.evaluate(() => window.pwned)).toBeUndefined()
  await expect(page.locator('main script, main img, main b')).toHaveCount(0)
  await expect(page.locator('.pbar')).toContainText('Neutral title')
  await expect(page.locator('.pbar')).not.toContainText('Demo')
})

test('a stale submit reloads the state from the server', async ({ page }) => {
  const state = { ...baseState, text: 'Read this.' }
  let reads = 0
  page.on('request', (r) => {
    if (r.url().endsWith('/api/session') && r.method() === 'GET') reads += 1
  })
  await fakeApi(page, {
    state,
    onAdvance: (route, json) => {
      // The server moved on: the next read returns a newer state with new text.
      state.revision = 4
      state.text = 'Newer text from the server.'
      return json(route, 409, { detail: 'revision 3 is not current' })
    },
  })
  await page.goto('/s/fake')
  await expect(page.getByText('Read this.')).toBeVisible()
  expect(reads).toBe(1)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText(/out of date/)).toBeVisible()
  await expect(page.getByText('Newer text from the server.')).toBeVisible()
  expect(reads).toBe(2)
})

test('wrong comprehension questions are marked when the study allows it', async ({ page }) => {
  const options = [
    { id: 'A', text: 'One' },
    { id: 'B', text: 'Two' },
  ]
  await fakeApi(page, {
    state: {
      ...baseState,
      kind: 'comprehension',
      text: 'Answer these.',
      comprehension_attempts_left: 1,
      comprehension_failed: true,
      comprehension_wrong_question_ids: ['q2'],
      comprehension_questions: [
        { id: 'q1', prompt: 'First?', options },
        { id: 'q2', prompt: 'Second?', options },
      ],
    },
  })
  await page.goto('/s/fake')
  await expect(page.getByText('Check this question again.')).toHaveCount(1)
  await expect(page.getByText('You have 1 attempt left.')).toBeVisible()
})

test('event kinds the study does not log are never collected or sent', async ({ page }) => {
  const sent = []
  await fakeApi(page, {
    state: {
      ...baseState,
      kind: 'item',
      log_events: ['paste'],
      honeypot_field: false,
      scratch_pad: { enabled: false, record: false },
      item: { prompt: 'Which?', options: [{ id: 'A', text: 'One' }] },
    },
    onAdvance: (route, json) => {
      sent.push(route.request().postDataJSON())
      return json(route, 409, { detail: 'stop here' })
    },
  })
  await page.goto('/s/fake')
  await expect(page.getByRole('radio').first()).toBeVisible() // the screen is up, listeners on
  await page.evaluate(() => {
    document.dispatchEvent(new Event('paste'))
    document.dispatchEvent(new Event('copy'))
    window.dispatchEvent(new Event('blur'))
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await page.getByRole('radio').first().check()
  await page.getByRole('button', { name: 'Submit answer' }).click()
  await expect.poll(() => sent.length).toBe(1)
  expect(sent[0].payload.events.map((e) => e.kind)).toEqual(['paste'])
})

// Explain mode ------------------------------------------------------------------------------

// Words that would give away an answer or a score. The route never sends them; neither may the
// panel show them.
// (The panel's fixed note says answers are not shown, and a purpose may say "not scored", so
// the check is on field names and on the recorded data.)
const GIVEAWAYS = /chosen_option|"correct"|"answer"|"score"|scratch_text/i

test('explain mode: the switch, the panel at each step, and nothing about answers', async ({
  page,
}) => {
  const explainCalls = []
  page.on('request', (request) => {
    if (request.url().includes('/api/session/explain')) explainCalls.push(request)
  })
  // What the explain route says about the session, in the order it said it. The attention item
  // falls at a random place, so it is found from these records (step: "attention") and never
  // by its position among the puzzles.
  const explained = []
  page.on('response', async (response) => {
    if (!response.url().includes('/api/session/explain') || !response.ok()) return
    explained.push(await response.json())
  })
  await begin(page, 'strategy_demo')
  const toggle = page.getByRole('switch', { name: 'Explain mode' })
  await expect(toggle).toBeVisible()
  await expect(toggle).not.toBeChecked()
  const panel = page.getByRole('complementary', { name: 'Explain mode' })
  await expect(panel).toHaveCount(0)
  expect(explainCalls).toHaveLength(0) // off: no request

  // It works from the keyboard: focus, then Space.
  await toggle.focus()
  await page.keyboard.press('Space')
  await expect(toggle).toBeChecked()
  await expect(panel).toBeVisible()
  await expect(panel.getByRole('heading', { name: 'What this step is for' })).toBeVisible()
  await expect(panel).toContainText('Consent comes first') // the consent step's purpose
  const request = explainCalls[0]
  expect(request.url()).not.toContain('token')
  expect(request.headers().authorization).toMatch(/^Bearer \S+/)
  // The record preview is collapsed until opened.
  const details = panel.locator('details')
  await expect(details).not.toHaveAttribute('open', '')
  await expect(panel.getByRole('heading', { name: 'What is recorded at this step' })).toBeVisible()
  await expect(panel).toContainText('What is recorded at this step')
  await noSideScroll(page)

  // Walk on: the panel follows each step, never shows answers, and the record is only the
  // latest of the current kind of step.
  let sawRecord = false
  let sawItem = false
  const itemLists = []
  const named = (data) => data.recorded.filter((r) => r.step === 'attention')
  for (let guard = 0; guard < 60; guard += 1) {
    const step = await stepOf(page)
    if (step === 'complete' || step === 'screened_out') break
    const purpose = await panel.locator('p').first().textContent()
    expect(purpose.length).toBeGreaterThan(10)
    // The design decisions sit under their own heading, as plain list items.
    await expect(panel.getByRole('heading', { name: 'Design decisions behind it' })).toBeVisible()
    const decisions = await panel.locator('ul.decisions li').allTextContents()
    expect(decisions.length).toBeGreaterThan(0)
    expect(decisions.join(' ')).not.toMatch(/better|worse|improve/i)
    if (step === 'item') sawItem = true
    if (!sawItem && explained.length > 0) {
      // No puzzle has been answered yet, so the attention item cannot have a record.
      expect(named(explained[explained.length - 1])).toHaveLength(0)
    }
    if (step === 'item') {
      // Every puzzle shows the same list, so the attention item cannot be picked out.
      itemLists.push(decisions.join('|'))
      expect(decisions.join(' ')).toContain('Attention item')
    }
    // An open step has no record of its own: the box says so, and shows no data. (The local
    // practice-feedback screen is the one exception: the practice answer was just stored.)
    const box = panel.locator('details').first()
    await box.locator('summary').click()
    if (step === 'practice_feedback') {
      await expect(box.locator('pre')).toHaveCount(1)
    } else {
      await expect(box.locator('pre')).toHaveCount(0)
      await expect(box).toContainText('Nothing')
    }
    if (step === 'item' || step === 'practice') {
      // An earlier record, if any, only under its own label.
      const earlier = panel.getByRole('heading', { name: 'Last recorded answer (an earlier step)' })
      if (await earlier.count()) {
        sawRecord = true
        const pre = panel.locator('pre')
        await expect(pre).toHaveCount(1)
        const shown = JSON.parse(await pre.textContent())
        expect(shown.step_kind).toBe(step)
        expect(
          Object.keys(shown).every((k) =>
            ['step_kind', 'step', 'task_type', 'aided', 'aid_source', 'response_ms'].includes(k),
          ),
        ).toBe(true)
      }
    } else {
      await expect(panel.getByRole('heading', { name: /Last recorded/ })).toHaveCount(0)
    }
    expect(await panel.innerText()).not.toMatch(GIVEAWAYS)
    const before = await position(page)
    await answerStep(page, 'strategy_demo')
    await waitForChange(page, before)
    // The panel asks again for the new step; wait for its answer before reading it.
    await expect(panel.getByRole('heading', { name: 'What this step is for' })).toBeVisible()
  }
  expect(sawRecord).toBe(true)
  expect(itemLists.length).toBeGreaterThan(2)
  expect(new Set(itemLists).size).toBe(1)
  // The attention item is named once it has been answered, wherever it fell: the last answer
  // the route gave holds exactly one such record, and no earlier answer held more than one.
  await expect.poll(() => explained.length).toBeGreaterThan(0)
  for (const data of explained) expect(named(data).length).toBeLessThanOrEqual(1)
  await expect.poll(() => named(explained[explained.length - 1]).length).toBe(1)
  // An item screen shows an attention record only under the earlier-step label (checked in the
  // loop above), so it never says which puzzle is the check before the answer.
  // Every request carried the token in the header only.
  for (const call of explainCalls) expect(call.url()).not.toMatch(/token|Bearer/i)
  // Switching off removes the panel.
  await toggle.uncheck()
  await expect(panel).toHaveCount(0)
})

test('explain mode with aid arms: arms are described, the arm and source are never shown', async ({
  page,
}) => {
  const explained = []
  page.on('response', async (response) => {
    if (!response.url().includes('/api/session/explain') || !response.ok()) return
    explained.push(await response.json())
  })
  await begin(page, 'arms_demo')
  await page.getByRole('switch', { name: 'Explain mode' }).check()
  const panel = page.getByRole('complementary', { name: 'Explain mode' })
  await expect(panel).toBeVisible()
  let sawItem = false
  for (let guard = 0; guard < 80; guard += 1) {
    const step = await stepOf(page)
    if (step === 'complete' || step === 'screened_out') break
    await expect(panel.getByRole('heading', { name: 'What this step is for' })).toBeVisible()
    const text = await panel.innerText()
    expect(text).not.toMatch(/ai_strategy|generic_tip|AI-written|aid_source/)
    if (step === 'instructions' || step === 'aid') {
      await expect(panel).toContainText('Aid arms: this study compares 2 different aids')
      await expect(panel).toContainText('never shown to a participant')
    }
    if (step === 'item') {
      const box = panel.locator('details').first()
      await box.locator('summary').click()
      await expect(panel.getByTestId('arms-hidden-note')).toBeVisible()
      const pre = panel.locator('pre')
      if (await pre.count()) {
        sawItem = true
        expect(Object.keys(JSON.parse(await pre.textContent()))).not.toContain('aid_source')
      }
    }
    const before = await position(page)
    await answerStep(page, 'arms_demo')
    await waitForChange(page, before)
    if (sawItem) break
  }
  expect(sawItem).toBe(true)
  await expect.poll(() => explained.length).toBeGreaterThan(0)
  for (const data of explained) {
    expect(data.arms_hidden).toBe(true)
    for (const record of data.recorded) expect(record.aid_source).toBeNull()
  }
})

test('explain mode: the panel describes the practice-feedback screen, and is after the puzzle', async ({
  page,
}) => {
  await begin(page, 'strategy_demo')
  await page.getByRole('switch', { name: 'Explain mode' }).check()
  const panel = page.getByRole('complementary', { name: 'Explain mode' })
  await walk(page, 'strategy_demo', (step) => step === 'practice')
  // After the panel is in the page after <main> (keyboard order), even though it shows on the right.
  const order = await page.evaluate(() => {
    const main = document.getElementById('main')
    const aside = document.getElementById('explain')
    return main.compareDocumentPosition(aside) & Node.DOCUMENT_POSITION_FOLLOWING
  })
  expect(order).toBeTruthy()
  // Answer the practice puzzles until the feedback screen shows.
  await page.getByRole('radio').first().check()
  await page.getByRole('button', { name: 'Submit answer' }).click()
  await expect(page.locator('main[data-step="practice_feedback"]')).toBeVisible()
  await expect(panel).toContainText('Practice feedback')
  // The decisions are the practice step's (the server is already on the next step).
  await expect(panel.locator('ul.decisions')).toContainText('Practice is not scored')
  await panel.locator('details').first().locator('summary').click()
  await expect(panel).toContainText('never scored')
  await expect(panel).toContainText('browser events') // kept from the practice step
  await expect(panel).not.toContainText('Consent comes first')
  // The record just stored for the practice puzzle is shown as this step's record.
  await panel.locator('details').first().locator('summary').click()
  const shown = JSON.parse(await panel.locator('pre').textContent())
  expect(shown.step_kind).toBe('practice')
  // On the next screen the box is closed again.
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.locator('main[data-step="practice"]')).toBeVisible()
  await expect(panel.locator('details').first()).not.toHaveAttribute('open', '')
  await panel.locator('details').first().locator('summary').click()
  await expect(panel).toContainText('text you type in the scratch pad are stored too')
})

test('explain mode: browser events are mentioned only when the study logs them', async ({
  page,
}) => {
  await fakeApi(page, {
    state: {
      ...baseState,
      mode: 'demo',
      is_demo: true,
      explain_mode: true,
      text: 'Read this.',
      log_events: [],
    },
    explainRoute: (route, json) =>
      json(route, 200, { step_kind: 'instructions', purpose: 'Read first.', recorded: [] }),
  })
  await page.goto('/s/fake')
  await page.getByRole('switch', { name: 'Explain mode' }).check()
  await expect(page.getByText('Read first.')).toBeVisible()
  await page.locator('aside summary').click()
  await expect(page.locator('aside')).not.toContainText('browser events')
})

test.describe('explain mode on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('the panel is stacked above the content and nothing scrolls sideways', async ({ page }) => {
    await begin(page, 'hints_demo')
    await page.getByRole('switch', { name: 'Explain mode' }).check()
    const panel = page.getByRole('complementary', { name: 'Explain mode' })
    await expect(panel).toBeVisible()
    const panelBox = await panel.boundingBox()
    const mainBox = await page.locator('main').boundingBox()
    expect(panelBox.y + panelBox.height).toBeLessThanOrEqual(mainBox.y + 1)
    await noSideScroll(page)
  })
})

test('a live study has no explain switch and never asks the explain route', async ({ page }) => {
  const explainRequests = []
  await fakeApi(page, {
    state: { ...baseState, mode: 'live', explain_mode: true, text: 'Read this.' }, // even if a state said so
    explainRequests,
  })
  await page.goto('/s/fake')
  await expect(page.getByText('Read this.')).toBeVisible()
  await expect(page.getByRole('switch')).toHaveCount(0)
  await expect(page.getByRole('complementary')).toHaveCount(0)
  expect(explainRequests).toHaveLength(0)
})

test('a demo study with explain mode off has no switch and never asks the route', async ({
  page,
}) => {
  const explainRequests = []
  await fakeApi(page, {
    state: { ...baseState, mode: 'demo', is_demo: true, explain_mode: false, text: 'Read this.' },
    explainRequests,
  })
  await page.goto('/s/fake')
  await expect(page.getByText('Read this.')).toBeVisible()
  await expect(page.getByRole('switch')).toHaveCount(0)
  expect(explainRequests).toHaveLength(0)
})

test('explain text from the server is shown as plain text', async ({ page }) => {
  await fakeApi(page, {
    state: { ...baseState, mode: 'demo', is_demo: true, explain_mode: true, text: 'Read this.' },
    explainRoute: (route, json) =>
      json(route, 200, {
        step_kind: 'instructions',
        purpose: '<img src=x onerror="window.pwned=3"><b>purpose</b>',
        decisions: ['<b>decision</b><script>window.pwned=4</script>'],
        decisions_by_kind: { instructions: ['<b>decision</b><script>window.pwned=4</script>'] },
        recorded: [],
      }),
  })
  await page.goto('/s/fake')
  await page.getByRole('switch', { name: 'Explain mode' }).check()
  await expect(page.getByText('<b>purpose</b>', { exact: false })).toBeVisible()
  await expect(page.getByText('<b>decision</b>', { exact: false })).toBeVisible()
  await expect(page.locator('aside img, aside b')).toHaveCount(0)
  expect(await page.evaluate(() => window.pwned)).toBeUndefined()
})
