// Sidebar: the page list is fixed by the docs plan; the pages are listed here in reading order.

/** @type {import('@docusaurus/plugin-content-docs').SidebarsConfig} */
const sidebars = {
  docs: [
    {
      type: 'category',
      label: 'Getting started',
      collapsible: false,
      items: ['overview', 'quick-start', 'demo-study'],
    },
    {
      type: 'category',
      label: 'Researcher guide',
      collapsible: false,
      items: ['study-dashboard', 'study-config', 'designs', 'data-quality', 'simulation', 'export'],
    },
    {
      type: 'category',
      label: 'Participants',
      collapsible: false,
      items: ['participant-view'],
    },
    {
      type: 'category',
      label: 'Integration guide',
      collapsible: false,
      items: ['prolific', 'embedding', 'self-hosting'],
    },
    {
      type: 'category',
      label: 'Agents',
      collapsible: false,
      items: ['coding-agent', 'study-setup-skill', 'llm-participants'],
    },
    {
      type: 'category',
      label: 'Reference',
      collapsible: false,
      items: ['config-reference', 'data-dictionary', 'data-governance', 'limitations', 'glossary', 'changelog'],
    },
  ],
};

export default sidebars;
