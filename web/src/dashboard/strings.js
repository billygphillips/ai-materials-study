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

  // Aid arms (Setup, Design, Data, Results)
  armsHeading: 'Aid arms',
  armsLead:
    'This study compares several aids. Each arm has its own aid library and a declared source. Participants are never told the arm or the source.',
  armsLeadOneLabel: 'Participants see every aid under one label.',
  armsLeadManyLabels:
    'The arms show participants different labels, which can tell them where an aid came from (the config check warns about this).',
  armsColArm: 'Arm',
  armsColLabel: 'Label',
  armsColSource: 'Declared source',
  armsColSeen: 'Participants see it called',
  armsColLibrary: 'Aid library',
  armsNoAidSeen: 'no aid shown',
  armsNoLibrary: 'none',
  sourceWords: { ai: 'AI', human: 'human', generic: 'generic', none: 'none' },
  comparisonsHeading: 'Planned comparisons',
  comparisonsLead: (n) =>
    `${n} comparisons, fixed before any data are collected. Each is the first arm minus the second, in percentage points of accuracy. Nothing else is compared, and Holm’s correction covers all ${n} together.`,
  comparisonKinds: {
    arm_vs_no_aid: 'each aid arm against no aid',
    declared: 'declared in the config',
  },
  armsRowAid: 'Aid labels',
  armsRowArms: 'Aid arms',
  armsSummary: (n) => `${n} (see below)`,
  colPositionLabel: 'Block position',
  colArmEachBlock: 'Arm of each block',
  colArmCondition: 'Arm',
  designArmsLead:
    'In a within-subjects study each block uses one arm, and the arms rotate across task types and block positions. In a between-subjects study each participant is placed in one arm.',
  armRotationHeading: 'Arm rotation',
  armRotationLead:
    'How often each task type is given each arm, and how often each arm comes in each block position, counted by the engine from the cells above.',
  colTaskArmCells: (arm) => `${arm} (cells)`,
  armBalanced:
    'Balanced: every arm appears equally often for every task type and in every block position.',
  armNotBalanced:
    'Not exactly balanced: some counts differ. Differences matter most for small samples.',
  armBalancedBetween: 'Balanced: every arm has the same number of cells.',
  armNotBalancedBetween: 'Not exactly balanced: the arms have different numbers of cells.',

  // Results page
  resultsHeading: 'Results',
  resultsLead:
    'The planned analysis for this study, shown on simulated participants only. Use the simulation to check that the analysis recovers an effect of the size you expect. Collected sessions are summarised in Data: kept and excluded counts, the reasons, and accuracy for kept sessions.',
  simLegend: 'Simulation (planning and demo only)',
  simLead:
    'Simulated participants with an effect you choose, to check the planned analysis before collecting data. Nothing is stored, and the numbers say nothing about real people.',
  simLiveNote:
    'This copy runs live studies. The simulation uses invented participants and is never study data.',
  fieldEffect: 'True aid effect (points)',
  fieldArmEffect: (name) => `True effect of ${name} (points)`,
  fieldArmEffectHelp: 'Each aid arm’s effect on accuracy compared with no aid. No aid is 0.',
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
  armsEffectHeading: 'Each arm against no aid, and the declared contrasts',
  armsEffectWithin:
    'Each person’s accuracy in one arm minus their accuracy in the other, averaged, in percentage points. 95% bootstrap CI that resamples participants.',
  armsEffectBetween:
    'Accuracy in one arm minus accuracy in the other, between the two groups, in percentage points. 95% bootstrap CI that resamples participants within each group.',
  armsHolmNote:
    'The 95% interval is not adjusted for the number of comparisons. Whether a comparison is significant is decided by the Holm-adjusted p-value, which corrects for all of them together: a comparison is significant when that p-value is below 0.05. Its interval can exclude 0 without the comparison being significant after the correction.',
  colComparison2: 'Comparison (1st minus 2nd)',
  colTrueDiff2: 'True (points)',
  colHolmP: 'Holm-adjusted p',
  colDecision: 'Decision',
  decisionSignificant: 'Significant (Holm)',
  decisionNot: 'Not significant (Holm)',
  colCiUnadjusted: '95% CI (unadjusted)',
  armsWithoutExclusions: 'Show the same comparisons without exclusions',
  armsChartAlt: (rows) =>
    `Chart of each planned comparison in percentage points with unadjusted 95% confidence intervals; the simulated differences are marked with open diamonds: ${rows}. A filled point is significant after Holm’s correction; an open point is not. The same numbers are in the table above.`,
  armsChartAltRow: (name, estimate, ci, decision, truth) =>
    `${name} ${estimate} (95% CI ${ci}), ${decision}, simulated difference ${truth}`,
  armsChartAxis: 'Difference (points, 95% CI)',
  armsEffectCaption: (n, significant) =>
    `After exclusions, ${significant} of ${n} planned comparisons are significant after Holm’s correction. A filled point is significant; an open point is not. The open diamonds are the differences that were simulated.`,
  armsTypeLead:
    'Each kind of participant is analysed on its own; the groups are never pooled. The same planned comparisons, after exclusions.',
  armsTypeCaption:
    'Only simulated people are analysed here. People and LLM agents will appear as their own rows once the Data section holds their sessions.',
  armsAccuracyHeading: 'Accuracy by arm',
  armsAccuracyLead:
    'Simulated people, after exclusions, one row per arm. This describes each arm; compare arms with the planned comparisons above. In a within-subjects study every person meets each arm on only some task types.',
  armsAccuracyAxis: 'Accuracy (%, 95% CI)',
  armsAccuracyAlt: (rows) =>
    `Chart of accuracy by arm with 95% confidence intervals: ${rows}. The same numbers are in the table below the chart.`,
  armsAccuracyCaption: (best, label) =>
    `The highest accuracy is in the arm “${label}” (${best}%). The intervals show how uncertain each figure is; they are not the comparisons.`,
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
  dataRateLimited:
    'Too many requests were sent to the data page just now, so it is not showing. Wait a minute and reload the page.',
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

  // Data page, arms
  dataArmsHeading: 'Accuracy by arm, from recorded sessions',
  dataArmsLead:
    'Recorded sessions that the exclusion rules keep, one row per participant type and arm. Types are never pooled and arms are never merged into “aided”.',
  dataArmsEmpty: 'No scored answers from kept sessions yet.',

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
  exportArms:
    'This study has aid arms. sessions.csv has arm (between-subjects) or arm_by_task (within-subjects), responses.csv has arm beside aid_source, and analysis_plan.md lists the arms, the planned comparisons and Holm’s correction.',
  exportNot:
    'Left out on purpose: session tokens, completion codes, the study-wide completion code and allowlist in the config, and the puzzles’ answer keys.',
  exportDownload: 'Download the export bundle',
  exportPreparing: 'Preparing the bundle…',
  exportDone: (name) => `Downloaded ${name}.`,
  exportFailed: 'The bundle could not be created. Try again in a moment.',

  // Power page
  powerHeading: 'Power',
  powerLead:
    'Power is the chance that a study of a given size finds an effect that is really there. Here it is worked out by simulation: the planned analysis is run on many simulated studies, and power is the share of them that find the effect. More participants means more power.',
  powerFailed: 'The power curve could not be loaded. Reload the page to try again.',
  powerCurveHeading: 'Power by number of sessions',
  powerNoCurve:
    'This study has no stored power curve. Run a small check below to see how power grows with the number of sessions.',
  powerCurveLead: (name) => `Power to detect: ${name}.`,
  powerAxisX: 'Sessions started (n)',
  powerAxisY: 'Power (% of studies)',
  powerTargetLabel: (pct) => `${pct}% target`,
  powerPlannedLabel: (n) => `Planned n = ${n}`,
  powerAtPlanned: (name, n, power, low, high, reps) =>
    `At the planned n of ${n}, power for ${name} is ${power}% (95% interval ${low}% to ${high}%, from ${reps} simulated studies at each n).`,
  powerPlannedOffGrid: (n) =>
    `The planned n of ${n} is not one of the n values on this curve, so its power is not shown. Read it between the nearest points.`,
  powerNeedsTarget: (n, pct) =>
    `The smallest n on this curve whose estimated power reaches ${pct}% is ${n}.`,
  powerNeedsTargetFirst: (n, pct) =>
    `Estimated power already reaches ${pct}% at ${n}, the smallest n on this curve, so ${n} or fewer would do. The curve does not go lower.`,
  powerOnDemandNote:
    'This is a rough check only. The planned n comes from the stored curve, or from running the command line with many more simulated studies per n (python -m cli power --reps 500), not from this check.',
  orFewer: (n) => `${n} or fewer`,
  seedsLine: (first, last, runs) => `${first} to ${last} (${runs} simulated studies each)`,
  powerNeverTarget: (pct) => `No n on this curve reaches an estimated ${pct}% power.`,
  powerBelowTarget: (pct) =>
    `The planned n is below ${pct}% estimated power. A larger sample, or a bigger effect than assumed, would be needed.`,
  powerIntervalLow: (pct, low) =>
    `The lower end of the interval at the planned n is under ${pct}%: power there could be as low as ${low}%.`,
  powerMonteCarlo: (reps, points) =>
    `Each point is a share of ${reps} simulated studies, so it has simulation error (Monte Carlo error): about ±${points} points near 80% power. The shaded band is the 95% interval. It reflects the simulation only. If the real effect is smaller than the assumed one, real power is lower.`,
  powerFewRuns: (reps) =>
    `Only ${reps} simulated studies per n: this curve is rough and can be off by 20 points or more. Use it to see the shape, not to choose a sample size.`,
  powerTable: 'Show the numbers as a table',
  colSessionsN: 'n',
  powerPlannedRow: 'planned n',
  powerChartAlt: (rows, planned, target) =>
    `Chart of power against the number of sessions, with a 95% interval: ${rows}. The planned n is ${planned}; the target is ${target}% power. The same numbers are in the table below the chart.`,
  powerChartAltRow: (name, points) => `${name}: ${points}`,
  contrastsHeading: 'Power for each planned comparison',
  contrastsLead: (n) =>
    `This study compares several aids. Each planned comparison has its own power, at the planned n of ${n}, with Holm’s correction over all of them. The smallest declared contrast is the one to size the study for: if power is enough for it, it is enough for the larger differences.`,
  colComparison: 'Comparison',
  colKindPower: 'Kind',
  colTrueDiff: 'True difference (points)',
  colPowerPlanned: 'Power at the planned n',
  colNeeds: 'Smallest n reaching the target',
  kindWords: {
    single: 'aid against no aid',
    declared: 'declared contrast',
    arm_vs_no_aid: 'arm against no aid',
  },
  smallestTag: 'Smallest declared contrast',
  notOnGrid: 'not on this curve',
  neverReaches: 'not reached',
  assumptionsHeading: 'Assumptions',
  assumptionsLead:
    'What the simulation put in. They are assumptions, not findings: change them and the curve changes.',
  assumptionsNone: 'The config does not record the assumptions of this curve.',
  rowEffect: 'True aid effect',
  rowArmEffects: 'True effect of each aid arm',
  rowBaseline: 'Accuracy without the aid',
  rowPersonSd: 'Differences between people (SD)',
  rowProblem: 'Problem participants simulated',
  rowReps: 'Simulated studies per n',
  rowResamples: 'Bootstrap resamples',
  rowSeed: 'Seed',
  rowRule: 'What counts as finding the effect',
  rowPlannedN: 'Planned n (sessions started)',
  rowCurveFile: 'Stored curve',
  pointsWord: 'points',
  problemLine: (a, b, c, d) =>
    `${a}% inattentive, ${b}% too fast, ${c}% who quit, ${d}% undeclared bots`,
  armEffectsLine: (pairs) => `${pairs}; no aid is 0`,
  reproduceHeading: 'Reproduce this curve',
  reproduceLead:
    'The command from the study’s config. Run it in the repository to compute the same curve again.',
  onDemandHeading: 'Run a small check',
  onDemandLead: (maxN, maxPoints, maxReps) =>
    `Runs a rough power check on this server, a rough check only: it is not a basis for a sample size. Up to ${maxPoints} values of n from 20 to ${maxN}, up to ${maxReps} simulated studies per n, one run at a time, and a few runs per hour from one address. The largest run takes about 15 seconds. It is rough: read the intervals.`,
  fieldPowerEffect: 'True aid effect (points)',
  fieldArmEffect: (name) => `True effect of ${name} (points)`,
  fieldPowerNs: 'Values of n (separated by commas)',
  fieldPowerReps: 'Simulated studies per n',
  fieldPowerSeed: 'Seed',
  powerEffectInvalid: 'Use a number from -30 to 30.',
  powerNsInvalid: (min, max, points) =>
    `Use up to ${points} whole numbers from ${min} to ${max}, separated by commas.`,
  powerRepsInvalid: (max) => `Use a whole number from 1 to ${max}.`,
  powerSeedInvalid: 'Use a whole number from 0 to 2147483647.',
  runPower: 'Run the check',
  runningPower: 'Running…',
  runFailed: 'The power check could not be run. Try again in a moment.',
  onDemandResult: 'Result of the small check',
  onDemandNote:
    'Simulated just now on this server, with the assumptions listed under it. Nothing is stored.',
  onDemandAssumptions:
    'Fixed for this check: accuracy without the aid 0.6, differences between people 8 points, 5% inattentive, 3% too fast, 5% who quit and 2% undeclared bots, 1000 bootstrap resamples.',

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
      body: 'The sidebar lists the sections of a study. This tour goes through Design, Results, Setup, Data, Power and Export.',
    },
    {
      title: 'Counterbalancing cells',
      body: 'Each participant is assigned one cell. A cell fixes the order of the task types and which condition each is shown in, so order and aid are spread evenly across participants instead of being chosen by hand. In a study with aid arms, a cell also says which arm each block uses, and the arms rotate across the cells.',
    },
    {
      title: 'Balance report',
      body: 'The engine counts how often each task type is aided and in which block position. Equal counts mean no task type is tied to the aid or to an early position. Unequal counts would bias the comparison, so check them before collecting data. With aid arms the same is counted for each arm.',
    },
    {
      title: 'Check the analysis on simulated data',
      body: 'Choose the size of the effect to put into simulated participants (one per aid arm in a study with arms), then press Generate. The simulation is for planning and demos only: nothing is stored and the numbers say nothing about real people.',
    },
    {
      title: 'Recovered effect',
      body: 'The table and chart show what the planned analysis estimated, with a 95% confidence interval, with and without the study’s exclusion rules. The dashed line marks the effect that was put in. If the analysis is sound, the interval usually covers it. With aid arms the table lists each arm against no aid and the contrasts declared in advance: the interval is not adjusted, and the decision uses the Holm-adjusted p-value.',
    },
    {
      title: 'Results by participant type',
      body: 'Each kind of participant is analysed on its own and the groups are never pooled: a result for simulated people says nothing about real people or about language models.',
    },
    {
      title: 'Accuracy by condition',
      body: 'Accuracy for each task type with and without the aid, labelled by where the aid came from (with aid arms: one row per arm). Where the intervals overlap, the data do not show a difference. Next, the sections about the real study.',
    },
    {
      title: 'Setup and validation',
      body: 'The study as its config defines it. The validation panel runs the same checks as the command line tool just now, and the config hash identifies this exact config: every session records the hash it was started with. With aid arms it lists each arm with its source, label and the planned comparisons.',
    },
    {
      title: 'Sessions by participant type',
      body: 'Real sessions are counted by status for each kind of participant on its own: people, demo visitors, scripted bots and language-model agents are never pooled. The table shows how many each exclusion rule leaves out. With aid arms, accuracy is shown for each arm and type, never pooled.',
    },
    {
      title: 'Power curve',
      body: 'Power is the chance that a study of this size finds an effect that is really there, worked out by simulating many studies. The curve shows power as the number of sessions grows, the dashed line marks the planned n, and the shaded band is the simulation’s own error. The assumptions below it are the ones the curve was built on.',
    },
    {
      title: 'Export',
      body: 'One zip with the sessions, responses and events as CSV files, a data dictionary, the config with its hash, the analysis plan (with the arms and the planned comparisons, when there are arms) and a README. Finish to close the tour; restart it from the sidebar.',
    },
  ],
}
