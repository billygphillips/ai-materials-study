// Study text (instructions, step text, aids, puzzles) is shown as plain text, never as HTML.
// React escapes every string child, so `<script>` in a study's text appears as the characters
// `<script>`. No file here sets HTML from a string (a test checks the source).
// This file uses createElement instead of JSX so a plain `node --test` can render it.
import { createElement } from 'react'

// Paragraphs are separated by a blank line.
export function splitParagraphs(text) {
  return String(text ?? '')
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean)
}

// Puzzle prompts put one statement per line; the last line is the question.
export function splitLines(text) {
  return String(text ?? '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

export function PlainText({ text, className = 'plain' }) {
  return createElement(
    'div',
    { className },
    ...splitParagraphs(text).map((part, index) => createElement('p', { key: index }, part)),
  )
}

export function PromptText({ text }) {
  const lines = splitLines(text)
  return createElement(
    'div',
    { className: 'prompt' },
    ...lines.map((line, index) =>
      createElement(
        'p',
        { key: index, className: index === lines.length - 1 ? 'ask' : undefined },
        line,
      ),
    ),
  )
}
