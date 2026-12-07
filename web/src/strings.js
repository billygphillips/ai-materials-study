// Every string the participant screens add (the study's own text comes from the API).
// Drafted by an agent; listed on tracking issue #69 for Billy to edit. Neutral on purpose:
// nothing here says which condition should do better, or where an aid came from.
export const S = {
  continue: 'Continue',
  submit: 'Submit answer',
  sending: 'Sending…',
  sendingStatus: 'Sending your answer…',
  chooseAnswer: 'Select one answer to continue.',
  answerAll: 'Answer every question to continue.',
  writeAnswer: 'Write an answer to continue.',
  sendFailed:
    'Your answer could not be sent. Check your connection, then press the button again. ' +
    'Pressing it again is safe: an answer is only counted once.',
  notAccepted: (detail) => `Your answer was not accepted: ${detail}`,
  refreshed: 'The page was out of date, so it has been refreshed. Please check your answer.',
  resumeFailed: 'Could not load your session.',
  loading: 'Loading…',

  beforeBegin: 'Before you begin',
  beginHelp: 'Enter the participant id from your study link, then press Begin.',
  participantId: 'Participant id',
  begin: 'Begin',
  starting: 'Starting…',

  consentHeading: 'Before you take part',
  instructionsHeading: 'Instructions',
  comprehensionHeading: 'Check your understanding',
  exampleHeading: 'Worked example',
  recallHeading: 'About your approach',
  feedbackHeading: 'Group finished',
  finalHeading: 'One last question',
  completeHeading: 'Thank you',
  screenedOutHeading: 'Thank you for your time',

  puzzle: (n, total) => `Puzzle ${n} of ${total}`,
  practice: (n, total) => `Practice puzzle ${n} of ${total}`,
  practiceTag: 'Practice: not scored',
  yourAnswer: 'Your answer',
  scratchLabel: 'Scratch pad',
  scratchOptional: '(optional, for your working-out)',
  scratchRecorded:
    'Saved with your answer but not scored. Please do not type your name or other personal details.',
  scratchNotRecorded:
    'Nothing typed here is saved or scored. Please do not type your name or other personal details.',
  scratchLimit: (used, max) =>
    `${used.toLocaleString('en-US')} of ${max.toLocaleString('en-US')} characters`,
  honeypotLabel: 'Leave this field empty',

  feedbackCorrect: 'Your answer was correct.',
  feedbackWrong: 'Your answer was not correct.',
  feedbackRight: (label) => `The correct answer was ${label}.`,
  feedbackYours: (label) => `You chose ${label}.`,
  feedbackNote: 'This was a practice puzzle, so it does not count.',

  exampleCorrect: (label) => `Correct answer: ${label}`,
  exampleSolution: 'Worked solution',

  attemptsLeft: (n) => (n === 1 ? 'You have 1 attempt left.' : `You have ${n} attempts left.`),
  attemptFailed: 'Not every answer was correct. Read the questions again and try once more.',
  wrongMarked: 'Check this question again.',
  question: (n) => `Question ${n}`,

  textLimit: (used, max) =>
    `${used.toLocaleString('en-US')} of ${max.toLocaleString('en-US')} characters`,
  textPlaceholder: 'Type your answer here',
}
