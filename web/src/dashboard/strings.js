// Every string the study dashboard adds (issue #94). Drafted by an agent; listed on tracking
// issue #69 for Billy to edit. Numbers and ids come from the API and are shown as plain text.
export const D = {
  // Frame
  studyLabel: 'Study',
  breadcrumbLabel: 'Breadcrumb',
  breadcrumbStudies: 'Studies',
  sidebarLabel: 'Study sections',
  loadingStudy: 'Loading the study…',
  studyNotFound: 'No study with that id is loaded on this copy.',
  backToStudies: 'Back to the studies',
  designFailed: 'The study could not be loaded. Reload the page to try again.',
  designWords: { within: 'within-subjects', between: 'between-subjects' },
  sections: {
    setup: 'Setup',
    design: 'Design',
    data: 'Data',
    results: 'Results',
    power: 'Power',
    export: 'Export',
  },
  // The sections that are not built yet: one plain sentence each.
  upcoming: {
    power:
      'Power will show how many participants the planned analysis needs for the effect you expect, from a simulated power curve.',
  },
  sectionNotFound: 'Section not found',
  sectionNotFoundHelp: 'Use the sidebar to open one of the sections of this study.',
  // Live copy without the token
  liveGate:
    'This server hosts research studies. The study dashboards on this copy need the researcher token.',

  // Design page
  designHeading: 'Design',
  designLead:
    'How participants are assigned. Each participant is given one counterbalancing cell, which fixes the order of the task types and which condition each is shown in. Cells are given out in turn.',
  designSummary: 'Study design',
  rowDesign: 'Design',
  rowConditions: 'Conditions',
  rowTaskTypes: 'Task types',
  rowItems: 'Scored items per block',
  rowOrder: 'Task order',
  rowAssignment: 'Condition assignment',
  rowStarting: 'Starting condition',
  rowPlanned: 'Planned sessions',
  conditionsJoin: ' vs ',
  cellsHeading: 'Counterbalancing cells',
  cellsLead: (n) => `${n} cells. A participant is assigned the next cell in this order.`,
  colCell: 'Cell',
  colCondition: 'Condition',
  colTaskOrder: 'Task order',
  colAided: 'With the aid',
  colUnaided: 'Without the aid',
  noneCell: 'none',
  balanceHeading: 'Balance report',
  balanceLead: 'Counted by the engine from the cells above.',
  colTask: 'Task type',
  colAidedIn: 'Aided in (cells)',
  colUnaidedIn: 'Unaided in (cells)',
  colPosition: (i) => `Block ${i} (cells)`,
  colCells: 'Cells',
  firstBlockAided: (share) =>
    `The first block is aided in ${Math.round(share * 100)}% of the cells.`,
  balanced:
    'Balanced: every task type is aided in as many cells as it is unaided and appears equally often in each block position.',
  notBalanced:
    'Not exactly balanced: some counts differ. Differences matter most for small samples.',
  balancedBetween: 'Balanced: every condition has the same number of cells.',
  notBalancedBetween: 'Not exactly balanced: the conditions have different numbers of cells.',

  // Results page
  resultsHeading: 'Results',
  resultsLead:
    'The planned analysis for this study. Once data is collected it runs on the real sessions, reported separately for each kind of participant. Until then, use the simulation to check that the analysis recovers an effect of the size you expect.',
  simLegend: 'Simulation (planning and demo only)',
  simLead:
    'Simulated participants with an effect you choose, to check the planned analysis before collecting data. Nothing is stored, and the numbers say nothing about real people.',
  simLiveNote:
    'This copy runs live studies. The simulation uses invented participants and is never study data.',
  fieldEffect: 'True aid effect (points)',
  armsPooledNote:
    'This study compares several aids. The numbers on this page treat all aid arms together as "aided" (pooled), so they are not the planned comparison. The per-arm analysis, with Holm-corrected comparisons, is in the command line: python -m cli analyze <file> --config <study config>.',
  fieldN: 'Participants',
  fieldBots: 'Undeclared bots (%)',
  fieldSeed: 'Seed',
  seedInvalid: 'Use a whole number from 0 to 2147483647.',
  generate: 'Generate',
  generating: 'Generating…',
  reset: 'Reset',
  generateFailed: 'The simulation could not be run. Try again in a moment.',
  emptyResults: 'Press Generate to simulate participants and run the planned analysis.',
  effectHeading: 'Recovered aid effect',
  effectWithin:
    'Each person’s accuracy with the aid minus without it, averaged, in percentage points. 95% bootstrap CI that resamples participants.',
  effectBetween:
    'Accuracy with the aid minus accuracy without it, between the two groups, in percentage points. 95% bootstrap CI that resamples participants within each group.',
  colAnalysis: 'Analysis',
  colEstimate: 'Estimate (points)',
  colCi: '95% CI',
  colN: 'n analysed',
  withExclusions: 'With exclusions',
  withoutExclusions: 'Without exclusions',
  trueEffect: 'True effect (simulated)',
  noInterval: 'no interval',
  effectCaptionCovers: (truth, est, ci) =>
    `The simulated aid effect was ${truth} points; the analysis estimated ${est} (95% CI ${ci}) after exclusions, so the interval covers it.`,
  effectCaptionMisses: (truth, est, ci) =>
    `The simulated aid effect was ${truth} points; the analysis estimated ${est} (95% CI ${ci}) after exclusions, and the interval does not cover it. A 95% interval misses the true value in about 1 run in 20 even when the analysis is sound; try another seed before drawing conclusions.`,
  effectCaptionNone: 'The data were too sparse for an interval.',
  effectChartAlt: (rows, truth) =>
    `Chart of the recovered aid effect in percentage points with 95% confidence intervals: ${rows}. The simulated true effect is ${truth}. The same numbers are in the table above.`,
  typeHeading: 'Results by participant type',
  typeLead:
    'Each kind of participant is analysed on its own; the groups are never pooled. Same planned analysis, after exclusions.',
  colParticipants: 'Participants',
  colSessions: 'Sessions',
  colTypeEffect: 'Aid effect (points)',
  typeCaption:
    'Only simulated people are analysed here. People and LLM agents will appear as their own rows once the Data section is built.',
  typeNames: {
    simulated: 'Simulated people',
    human: 'People',
    human_demo: 'Demo visitors',
    bot: 'Bots',
    llm_agent: 'LLM agents',
  },
  typeTags: {
    simulated: 'Simulated',
    human: 'Human',
    human_demo: 'Demo',
    bot: 'Bot',
    llm_agent: 'LLM agent',
  },
  accuracyHeading: 'Accuracy by condition and task type',
  accuracyLead:
    'Simulated people, after exclusions. Conditions are labelled by where the aid came from.',
  accuracyAxis: 'Accuracy (%, 95% CI)',
  effectAxis: 'Aid effect (percentage points, 95% CI)',
  colAccuracy: 'Accuracy (%)',
  colRowsN: 'Participants',
  colResponses: 'Responses',
  accuracyTable: 'Show the numbers as a table',
  accuracyCaption: (higher, total, aidedLabel) =>
    `Accuracy is higher with the ${aidedLabel} for ${higher} of ${total} task types.`,
  accuracyOverlap: (tasks) => ` The two intervals overlap for ${tasks}.`,
  accuracyChartAlt: (rows) =>
    `Chart of accuracy by condition for each task type, with 95% confidence intervals: ${rows}. The same numbers are in the table below the chart.`,
  noAid: 'No aid',

  // Provenance line
  provDemo: 'Demo data',
  provSimulated: 'Simulated data',
  provSample: (n, seed) => `simulated people, n = ${n} (seed ${seed})`,
  provAids: 'aids:',
  provAbout: 'About the data',

  // Setup page
  setupHeading: 'Setup',
  setupLead:
    'The study as its config defines it, and whether the study checks pass. The config is edited as a file, not here.',
  setupFailed: 'The setup could not be loaded. Reload the page to try again.',
  validationHeading: 'Validation',
  validationLead: 'The same checks as the command line tool (cli validate), run again just now.',
  validationOk: 'Passes: the config, the materials and the aid library agree with each other.',
  validationBad: 'Does not pass. Fix these and restart the server:',
  validationWarnings: 'Warnings',
  rowStudy: 'Study',
  rowVersion: 'Version',
  rowHash: 'Config hash',
  rowMode: 'Mode',
  modeWords: {
    demo: 'demo (invented materials allowed)',
    live: 'live (invented materials refused)',
  },
  rowAid: 'Aid',
  aidLine: (label, display, selection) =>
    `shown to participants as "${label}"; display: ${display}; selection: ${selection}`,
  rowMaterials: 'Materials',
  materialsFake: 'All content is invented (flagged as fake).',
  materialsReal: 'Not flagged as invented.',
  rowCaps: 'Limits',
  capsLine: (max, perIp) => `${max} sessions at most; ${perIp} starts per address per hour`,
  allowlistOn: 'only listed participant ids may start',
  rowExclusions: 'Exclusion rules',
  rowChecks: 'Quality checks',
  rowAnalysis: 'Planned analysis',
  analysisLine: (primary, secondary) =>
    secondary.length ? `${primary}; secondary: ${secondary.join(', ')}` : primary,
  none: 'none',
  configHeading: 'Configuration',
  itemsHeading: 'Items and aids per task type',
  itemsLead: 'Counted in the materials files and the aid library this study points to.',
  colScored: 'Scored items',
  colPractice: 'Practice',
  colAttention: 'Attention',
  colAids: 'Aids',
  flowHeading: 'Participant flow',
  flowLead: 'The steps a participant goes through, in order, from the config.',
  colStep: 'Step',
  colDetail: 'What happens',

  // Data page
  dataHeading: 'Data',
  dataLead:
    'The sessions collected for this study. Each kind of participant is counted on its own; the groups are never pooled.',
  dataFailed: 'The data could not be loaded. Reload the page to try again.',
  dataEmpty: 'No sessions have been recorded for this study yet.',
  sessionsHeading: 'Sessions by participant type and status',
  colInProgress: 'In progress',
  colComplete: 'Complete',
  colScreenedOut: 'Screened out',
  colTotal: 'Total',
  colExcluded: 'Excluded',
  colKept: 'Kept',
  sessionsCaption:
    'Excluded sessions are left out of the accuracy numbers below by the study’s exclusion rules; they stay in the export.',
  reasonsHeading: 'Exclusions and quality flags',
  reasonsLead:
    'Why sessions are excluded or flagged, per kind of participant. One session can match several.',
  reasonsEmpty: 'No session has been excluded or flagged.',
  colKind: 'Kind',
  colName: 'Rule or flag',
  kindWords: { exclusion: 'Exclusion rule', flag: 'Quality flag' },
  dataAccuracyHeading: 'Accuracy by condition, from recorded sessions',
  dataAccuracyLead:
    'Recorded sessions that the exclusion rules keep, per kind of participant and task type.',
  dataAccuracyEmpty: 'No scored answers from kept sessions yet.',
  dataProvenance: (mode, version, hash) =>
    `${mode === 'demo' ? 'Demo data' : 'Study data'} · ${version} · ${hash} · no participant identifiers on this page`,
  unreadableNote: (n) =>
    `${n} session(s) were stored in an older format and are left out of the counts that need their answers.`,
  otherVersions: (n) => `The sessions come from ${n} versions of the config.`,

  // Export page
  exportHeading: 'Export',
  exportLead:
    'Everything needed to analyse and archive the study, in one zip file. It contains the participants’ own answers and ids, so handle it as personal data.',
  exportContents: 'What the bundle contains',
  exportFiles: [
    [
      'sessions.csv',
      'one row per session, with the participant type, status and exclusion verdict',
    ],
    ['responses.csv', 'one row per recorded step, including the scored answers'],
    ['events.csv', 'browser events (paste, copy, blur, visibility) the config asked to log'],
    ['data_dictionary.md', 'every column of the three files, with its meaning'],
    ['config_snapshot.json and config_hash.txt', 'the config and its SHA-256 hash'],
    ['analysis_plan.md', 'the planned analyses and the exclusion rules'],
    ['provenance.json', 'what produced the bundle, counts and a hash for each file'],
    ['README.txt', 'what each file is, and what to check before analysing'],
  ],
  exportNot:
    'Left out on purpose: session tokens, completion codes, the study-wide completion code and allowlist in the config, and the puzzles’ answer keys.',
  exportDownload: 'Download the export bundle',
  exportPreparing: 'Preparing the bundle…',
  exportDone: (name) => `Downloaded ${name}.`,
  exportFailed: 'The bundle could not be created. Try again in a moment.',

  // Guided tour
  tourStep: (n, total) => `Guided tour · step ${n} of ${total}`,
  tourEnd: 'End tour',
  tourBack: 'Back',
  tourNext: 'Next',
  tourFinish: 'Finish',
  tourStart: 'Start guided tour',
  tourRestart: 'Restart guided tour',
  tourLabel: 'Guided tour',
  tourHint: 'Arrow keys move between steps; Escape ends the tour.',
  tourWait: 'Next is enabled once you have generated a dataset.',
  tourSteps: [
    {
      title: 'The study dashboard',
      body: 'The sidebar lists the sections of a study. Design, Results, Setup, Data and Export are built; Power is described and will follow. This tour covers the built sections, starting with Design and Results.',
    },
    {
      title: 'Counterbalancing cells',
      body: 'Each participant is assigned one cell. A cell fixes the order of the task types and which condition each is shown in, so order and aid are spread evenly across participants instead of being chosen by hand.',
    },
    {
      title: 'Balance report',
      body: 'The engine counts how often each task type is aided and in which block position. Equal counts mean no task type is tied to the aid or to an early position. Unequal counts would bias the comparison, so check them before collecting data.',
    },
    {
      title: 'Check the analysis on simulated data',
      body: 'Choose the size of the effect to put into simulated participants, then press Generate. The simulation is for planning and demos only: nothing is stored and the numbers say nothing about real people.',
    },
    {
      title: 'Recovered effect',
      body: 'The table and chart show what the planned analysis estimated, with a 95% confidence interval, with and without the study’s exclusion rules. The dashed line marks the effect that was put in. If the analysis is sound, the interval usually covers it.',
    },
    {
      title: 'Results by participant type',
      body: 'Each kind of participant is analysed on its own and the groups are never pooled: a result for simulated people says nothing about real people or about language models.',
    },
    {
      title: 'Accuracy by condition',
      body: 'Accuracy for each task type with and without the aid, labelled by where the aid came from. Where the intervals overlap, the data do not show a difference. Next, the sections about the real study.',
    },
    {
      title: 'Setup and validation',
      body: 'The study as its config defines it. The validation panel runs the same checks as the command line tool just now, and the config hash identifies this exact config: every session records the hash it was started with.',
    },
    {
      title: 'Sessions by participant type',
      body: 'Real sessions are counted by status for each kind of participant on its own: people, demo visitors, scripted bots and language-model agents are never pooled. The table shows how many each exclusion rule leaves out.',
    },
    {
      title: 'Export',
      body: 'One zip with the sessions, responses and events as CSV files, a data dictionary, the config with its hash, the analysis plan and a README. Finish to close the tour; restart it from the sidebar.',
    },
  ],
}
