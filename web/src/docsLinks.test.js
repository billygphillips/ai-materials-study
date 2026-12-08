// Docs pages live under /docs/ on the documentation site; only the site's home page is at the root.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('the base for docs pages ends in /docs/', () => {
  assert.match(read('./components/AppBar.jsx'), /DOCS_PAGES_URL = `\$\{DOCS_URL\}docs\/`/)
})

test('no link builds a page address straight from the site root', () => {
  for (const file of ['./pages/StudiesPage.jsx', './dashboard/Provenance.jsx']) {
    assert.doesNotMatch(read(file), /\$\{DOCS_URL\}[a-z]/, file)
  }
})
