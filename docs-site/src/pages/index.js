import React from 'react';
import Layout from '@theme/Layout';
import Link from '@docusaurus/Link';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import useBaseUrl from '@docusaurus/useBaseUrl';

// Card titles match the sidebar page titles (docs-site/sidebars.js).
const cards = [
  {
    title: 'Overview',
    to: '/docs/overview',
    text: 'What the template is for, which studies it suits, and the questions researchers usually ask first.',
  },
  {
    title: 'Using the study dashboard',
    to: '/docs/study-dashboard',
    text: 'A walkthrough for researchers: the dashboard section by section, from setup to export.',
  },
  {
    title: 'What participants see',
    to: '/docs/participant-view',
    text: 'A session from the participant’s side, from consent to the completion code, and what is recorded at each step.',
  },
  {
    title: 'Setting up a study with a coding agent',
    to: '/docs/coding-agent',
    text: 'How a coding agent can write and check a study config with you.',
  },
];

const more = [
  {label: 'Quick start', to: '/docs/quick-start'},
  {label: 'Self-hosting your own copy', to: '/docs/self-hosting'},
  {label: 'Running a study on Prolific', to: '/docs/prolific'},
  {label: 'Config reference', to: '/docs/config-reference'},
  {label: 'Limitations', to: '/docs/limitations'},
];

export default function Home() {
  const {siteConfig} = useDocusaurusContext();
  const {siteName, demoUrl} = siteConfig.customFields;
  return (
    <Layout title={siteName} description="A reusable template for experiments with a correct answer.">
      <main className="docs-home">
        <h1>{siteName}</h1>
        <p className="docs-home__desc">
          A reusable template for experiments that test people or language models on tasks with a
          correct answer, with or without an aid such as a strategy or a hint. It handles the
          design, the participant interface, data collection and analysis. Running a standard study
          needs little programming, and a coding agent can help with the setup.
        </p>
        <div className="docs-home__cards">
          {cards.map((c) => (
            <Link key={c.title} className="docs-home__card" to={useBaseUrl(c.to)}>
              <strong>{c.title}</strong>
              <span>{c.text}</span>
            </Link>
          ))}
          <Link className="docs-home__card" href={demoUrl}>
            <strong>Open the demo study</strong>
            <span>
              Opens the demo study in the app. Its participants are simulated people and a labelled
              language-model run, so the data is not real.
            </span>
          </Link>
        </div>
        <p className="docs-home__more">
          Running a study of your own:{' '}
          {more.map((m) => (
            <Link key={m.label} to={m.to}>
              {m.label}
            </Link>
          ))}
        </p>
      </main>
    </Layout>
  );
}
