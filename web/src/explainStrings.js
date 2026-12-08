// Every string the explain panel adds. Drafted by an agent; quoted in full on tracking issue
// #69 for Billy to edit. (The one-sentence purpose of each step comes from the API.)
const puzzleEmpty = (scratch) =>
  'Nothing has been recorded for this step yet. It is stored when you submit your answer, with: step_kind, task_type, aided, aid_source, response_ms (the option you choose' +
  (scratch ? ' and the text you type in the scratch pad are' : ' is') +
  ' stored too, but not shown here).'

export const E = {
  switchLabel: 'Explain mode',
  panelLabel: 'Explain mode',
  purposeHeading: 'What this step is for',
  decisionsHeading: 'Design decisions behind it',
  recordedHeading: 'What is recorded at this step',
  recordedSummary: 'Stored response, abridged',
  earlierHeading: 'Last recorded answer (an earlier step)',
  earlierNote: 'This belongs to an earlier step of the same kind, not to the one on screen.',
  practiceFeedbackPurpose:
    'Practice feedback: after a practice puzzle you see whether your answer was right. Practice puzzles are not scored, and this screen is not stored.',
  // Why a step shows no record: it is stored only when the step is submitted.
  emptyDefault:
    'Nothing has been recorded for this step yet. Its record is stored when you continue.',
  empty: {
    consent:
      'Nothing has been recorded for this step yet. Your agreement is stored when you continue.',
    // A puzzle's record: the scratch pad text is part of it only when the study records it.
    practice: (scratch) => puzzleEmpty(scratch),
    item: (scratch) => puzzleEmpty(scratch),
    comprehension:
      'Nothing has been recorded for this step yet. Each attempt is stored when you submit it.',
    recall:
      'Nothing has been recorded for this step yet. It is stored when you continue, with the text you write (not shown here).',
    final:
      'Nothing has been recorded for this step yet. It is stored when you continue, with the text you write (not shown here).',
    complete: 'Nothing more is recorded: the session has ended.',
  },
  notShownFeedback:
    'The feedback comes from the server. Practice answers are checked to give you feedback but are never scored, and this panel shows no answers.',
  notShown: 'Whether an answer is correct is worked out on the server and is not shown here.',
  armsHidden:
    'This study compares several aids. Which one you were given, and where it came from, is recorded with every answer but is left out of this view, so that this panel cannot tell you.',
  eventsNote: (kinds) => ` The session also stores these browser events: ${kinds.join(', ')}.`,
  demoOnly: 'Explain mode exists only in demo mode. It is switched off for real studies.',
  loading: 'Loading…',
  failed: 'Could not load the explanation for this step.',
}
