import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { PlainText, PromptText, splitLines, splitParagraphs } from './plainText.js'

const SCRIPT = '<script>window.pwned = true</script> and <img src=x onerror=alert(1)>'

test('a <script> in study text is shown as characters, not run or parsed', () => {
  const html = renderToStaticMarkup(createElement(PlainText, { text: SCRIPT }))
  assert.ok(!html.includes('<script'), html)
  assert.ok(!html.includes('<img'), html)
  assert.ok(html.includes('&lt;script&gt;window.pwned = true&lt;/script&gt;'), html)
})

test('puzzle prompts are plain text too', () => {
  const html = renderToStaticMarkup(createElement(PromptText, { text: `${SCRIPT}\nWho?` }))
  assert.ok(!html.includes('<script'), html)
  assert.ok(html.includes('&lt;script&gt;'), html)
  assert.ok(html.includes('<p class="ask">Who?</p>'), html)
})

test('paragraphs split on blank lines and lines on newlines', () => {
  assert.deepEqual(splitParagraphs('One.\n\nTwo\nstill two.\n\n\n  Three. '), [
    'One.',
    'Two\nstill two.',
    'Three.',
  ])
  assert.deepEqual(splitLines('a\n\n b \nc'), ['a', 'b', 'c'])
  assert.deepEqual(splitParagraphs(null), [])
})

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return sourceFiles(path)
    return /\.(jsx?|html)$/.test(name) && !name.endsWith('.test.js') ? [path] : []
  })
}

test('no source file sets HTML from a string', () => {
  const offenders = sourceFiles(new URL('.', import.meta.url).pathname).filter((file) =>
    /dangerouslySetInnerHTML|\.innerHTML\s*=|insertAdjacentHTML/.test(readFileSync(file, 'utf8')),
  )
  assert.deepEqual(offenders, [])
})
