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
const REPO_URL = 'https://github.com/billygphillips/ai-materials-study';

/** @type {import('@docusaurus/types').Config} */
const config = {
  title: SITE_NAME,
  tagline: 'A template for experiments with a correct answer',
  favicon: 'img/favicon.svg',

  future: {
    v4: true,
  },

  url: 'https://billygphillips.github.io',
  baseUrl: '/ai-materials-study/',

  organizationName: 'billygphillips',
  projectName: 'ai-materials-study',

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
        copyright: 'Personal project, not an official tool of any institution. Released under the MIT licence.',
      },
      prism: {
        theme: prismThemes.github,
      },
    }),
};

export default config;
