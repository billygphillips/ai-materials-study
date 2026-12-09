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
    text: 'What the template is for, which designs it runs, what it records and what it costs, with its limits stated.',
  },
  {
    title: 'Using the study dashboard',
    to: '/docs/study-dashboard',
    text: 'A walkthrough for researchers: the six sections of the dashboard, from setup to export.',
  },
  {
    title: 'What participants see',
    to: '/docs/participant-view',
    text: 'A session seen by the participant, consent through completion code, with what gets recorded in each step.',
  },
  {
    title: 'Setting up a study with a coding agent',
    to: '/docs/coding-agent',
    text: 'How a coding agent can help you write a study config and run its checks.',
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
  // The demo study's dashboard, with the guided tour started at its first step.
  const demoStudyUrl = `${demoUrl}/studies/strategy_demo/design?tour=1`;
  return (
    <Layout title={siteName} description="A reusable template for experiments with a correct answer.">
      <main className="docs-home">
        <h1>{siteName}</h1>
        <p className="docs-home__desc">
          StudyRig is a reusable template for experiments in which people or language models face
          tasks that have a correct answer, shown either with an aid like a strategy or hint or
          without one. It covers the design, the participant interface, collecting the data and analysing it. Setting up a standard
          study needs no programming, and a coding agent can help with the setup.
        </p>
        <p className="docs-home__note">
          Language models can take part from your own machine; the public demo never calls one. The public demo is
          invented data. Sessions that visitors start are deleted once they are more than 24 hours old; the shared demo dataset of simulated people and labelled bots stays.
        </p>
        <div className="docs-home__cards">
          {cards.map((c) => (
            <Link key={c.title} className="docs-home__card" to={useBaseUrl(c.to)}>
              <strong>{c.title}</strong>
              <span>{c.text}</span>
            </Link>
          ))}
          <Link className="docs-home__card" href={demoStudyUrl}>
            <strong>The demo study</strong>
            <span>
              Opens the demo study's dashboard in the app and starts its guided tour. The data is
              invented: its participants are simulated people and labelled scripted bots.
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
