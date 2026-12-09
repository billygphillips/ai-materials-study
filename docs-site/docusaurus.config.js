// @ts-check
// `@type` JSDoc annotations allow editor autocompletion and type checking
// (when paired with `@ts-check`).
// There are various equivalent ways to declare your Docusaurus config.
// See: https://docusaurus.io/docs/api/docusaurus-config

import {themes as prismThemes} from 'prism-react-renderer';

// This runs in Node.js - Don't use client-side code here (browser APIs, JSX...)

// The template's name: change it here and it changes everywhere on the site.
const SITE_NAME = 'StudyRig';
const VERSION = 'v0.1.0';
const DEMO_URL = 'https://ams-web-rqvg.onrender.com';
const REPO_URL = 'https://github.com/billygphillips/studyrig';

/** @type {import('@docusaurus/types').Config} */
const config = {
  title: SITE_NAME,
  tagline: 'A template for experiments with a correct answer',
  favicon: 'img/favicon.svg',

  future: {
    v4: true,
  },

  url: 'https://billygphillips.github.io',
  baseUrl: '/studyrig/',

  organizationName: 'billygphillips',
  projectName: 'studyrig',

  onBrokenLinks: 'throw',

  customFields: {siteName: SITE_NAME, demoUrl: DEMO_URL},

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  presets: [
    [
      'classic',
      /** @type {import('@docusaurus/preset-classic').Options} */
      ({
        docs: {
          sidebarPath: './sidebars.js',
          breadcrumbs: true,
          editUrl: `${REPO_URL}/tree/main/docs-site/`,
        },
        blog: false,
        theme: {
          customCss: './src/css/custom.css',
        },
      }),
    ],
  ],

  themeConfig:
    /** @type {import('@docusaurus/preset-classic').ThemeConfig} */
    ({
      colorMode: {
        defaultMode: 'light',
        disableSwitch: true,
        respectPrefersColorScheme: false,
      },
      announcementBar: {
        id: 'work-in-progress-v0-1',
        content: `StudyRig is a work in progress (v0.1). Feedback is welcome on <a target="_blank" rel="noopener noreferrer" href="${REPO_URL}/issues">GitHub</a>.`,
        backgroundColor: '#e3f2fd',
        textColor: '#111418',
        isCloseable: true,
      },
      navbar: {
        title: SITE_NAME,
        items: [
          {to: '/docs/overview', label: 'Docs', position: 'left', activeBaseRegex: '/docs/'},
          {href: DEMO_URL, label: 'Open demo', position: 'right'},
          {href: REPO_URL, label: 'GitHub', position: 'right'},
          {
            href: `${REPO_URL}/blob/main/CHANGELOG.md`,
            label: VERSION,
            position: 'right',
            className: 'docs-version',
          },
        ],
      },
      footer: {
        style: 'light',
        copyright: 'Personal project of Billy Phillips, not an official tool of any institution. Released under the MIT licence.',
      },
      prism: {
        theme: prismThemes.github,
      },
    }),
};

export default config;
