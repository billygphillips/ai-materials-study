import assert from 'node:assert/strict'
import { test } from 'node:test'
import { armsText, conditionsText, designText, safeHttpUrl, sessionLines } from './studiesView.js'

test('conditions are joined by their labels', () => {
  assert.equal(
    conditionsText([{ label: 'AI-written strategy' }, { label: 'No aid' }]),
    'AI-written strategy vs No aid',
  )
  assert.equal(conditionsText(undefined), '')
})

test('design wording', () => {
  assert.equal(designText('within'), 'Within-subjects')
  assert.equal(designText('between'), 'Between-subjects')
})

test('session lines skip zeros, keep a fixed order and pluralise', () => {
  assert.deepEqual(sessionLines({ human: 0, human_demo: 0, bot: 0, llm_agent: 0 }), [])
  assert.deepEqual(sessionLines({ llm_agent: 1, bot: 1200 }), [
    '1,200 bot sessions',
    '1 LLM agent session',
  ])
  assert.deepEqual(sessionLines({ human_demo: 3 }), ['3 demo visitor sessions'])
  assert.deepEqual(sessionLines(undefined), [])
})

test('only http and https addresses become links', () => {
  assert.equal(safeHttpUrl('https://github.com/x/y'), 'https://github.com/x/y')
  assert.equal(safeHttpUrl('javascript:alert(1)'), null)
  assert.equal(safeHttpUrl('not a url'), null)
  assert.equal(safeHttpUrl(null), null)
})

test('simulated sessions are counted too', () => {
  assert.deepEqual(sessionLines({ simulated: 200 }), ['200 simulated people'])
})

test('the studies list names the arms with their declared sources', () => {
  const arms = [
    { name: 'ai_strategy', short_label: 'ai strategy', source: 'ai' },
    { name: 'generic_tip', short_label: 'generic tip', source: 'generic' },
    { name: 'no_aid', short_label: 'no aid', source: 'none' },
  ]
  assert.equal(armsText(arms), 'ai strategy (AI), generic tip (generic), no aid')
  assert.equal(armsText(undefined), '')
})
