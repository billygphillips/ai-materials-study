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
  linkBeginHelp: (id) => `Your participant id is ${id}. Press Begin when you are ready.`,
  missingIdHeading: 'Your link is missing something',
  missingIdBody:
    'This study link does not include your participant id, so the study cannot start. ' +
    'Go back to the page or message where you found the study and open the link again. ' +
    'If it still does not work, contact the person who invited you.',

  completionLabel: 'Your completion code',
  completionHelp: 'Keep this code. Enter it where you were asked for it.',
  copyCode: 'Copy code',
  codeCopied: 'Code copied.',
  copyFailed: 'The code could not be copied. Select it and copy it by hand.',
  redirectNotice: (host, seconds) =>
    `In ${seconds} seconds you will be sent on to ${host}. Your completion code is added to the address.`,
  redirectFramedNotice: (host) =>
    `Press the link to continue to ${host}. Your completion code is added to the address.`,
  redirectLink: (host) => `Continue to ${host}`,
  redirectBlocked:
    'You could not be sent on automatically. Use the completion code above where you were asked for it.',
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
  feedbackRight: (label) => `The correct answer was ${label}`,
  feedbackYours: (label) => `You chose ${label}`,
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

  // Researcher side: the studies list page (issue #58). Also listed on #69.
  studiesHeading: 'Studies',
  studiesLead:
    'The studies on this copy. Each one tests people or language models on tasks that have a ' +
    'correct answer, with or without an aid, and is defined by one config file.',
  demoNoticeLead: 'This is a demo copy.',
  demoNoticeRest:
    ' The studies here are demonstrations: their sessions come from visitors trying the demo, and ' +
    'nothing recorded is used for research. ' +
    'Real studies run on your own copy; see ',
  demoNoticeLink: 'Self-hosting your own copy',
  colStudy: 'Study',
  colDesign: 'Design',
  colConditions: 'Conditions',
  colStatus: 'Status',
  colSessions: 'Sessions',
  colActions: 'Actions',
  designWithin: 'Within-subjects',
  designBetween: 'Between-subjects',
  statusDemo: 'Demo',
  statusLive: 'Live',
  conditionsJoin: ' vs ',
  armsLabel: 'Aid arms:',
  armSourceWords: { ai: 'AI', human: 'human', generic: 'generic' },
  noSessions: 'No sessions yet',
  sessionKinds: {
    human: ['person', 'people'],
    human_demo: ['demo visitor session', 'demo visitor sessions'],
    bot: ['bot session', 'bot sessions'],
    simulated: ['simulated person', 'simulated people'],
    llm_agent: ['LLM agent session', 'LLM agent sessions'],
  },
  openDashboard: 'Open dashboard',
  previewAsParticipant: 'Preview as participant',
  openDashboardFor: (id) => `Open dashboard for ${id}`,
  previewFor: (id) => `Preview ${id} as participant`,
  noStudies: 'No studies are loaded on this copy.',
  addStudyBefore: 'To add a study to your own copy, put its config file in ',
  addStudyMiddle: ', check it with ',
  addStudyAfter: ', then restart or redeploy the app; it then appears here. See ',
  addStudyLink: 'Setting up a study from a config file',
  loadingStudies: 'Loading studies…',
  studiesFailed: 'The list of studies could not be loaded. Reload the page to try again.',
  docsHeading: 'Documentation',
  docsOverview: 'Overview',
  docsQuickStart: 'Quick start',
  docsDemo: 'The demo study',
  docsDashboard: 'Using the study dashboard',
  docsAll: 'All documentation',
  aboutHeading: 'About this copy',
  aboutVersion: 'Version',
  aboutMode: 'Mode',
  aboutData: 'Data',
  aboutSource: 'Source',
  aboutSourceLink: 'GitHub',
  aboutDataUnknown: 'Not reported by the server.',

  // A live copy: what a visitor without a study link sees, and the researcher token prompt.
  liveNeutral:
    'This server hosts research studies. If you are taking part in one, please open the link you were given.',
  researcherAccess: 'Researcher access',
  tokenHelp:
    'The studies on this copy and their dashboards need the researcher token set by whoever runs it. ' +
    'It is kept in this browser tab only until you close or reload it, and is never put in the address.',
  tokenLabel: 'Researcher token',
  tokenSubmit: 'Show studies',
  tokenChecking: 'Checking…',
  tokenRejected: 'That token was not accepted. Check it and try again.',
  tokenEmpty: 'Enter the researcher token to continue.',
  tokenExpired: 'The token was not accepted, so it was forgotten. Enter it again.',
  tokenError: 'The token could not be checked. Try again in a moment.',
}
