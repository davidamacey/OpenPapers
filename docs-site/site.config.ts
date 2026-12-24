/**
 * Single site-identity module, as in the other Open* docs sites (OpenAudio, OpenSpeakers,
 * OpenCutRoom): every project-specific value lives here, in `src/data/*.json`, `docs/**` and
 * `static/img/**`. No client-only code, so both docusaurus.config.ts and React components import it.
 */

export type SiteLink = {label: string; to?: string; href?: string};
export type SiteLinkGroup = {title: string; items: SiteLink[]};

const githubRepo = 'https://github.com/davidamacey/OpenPapers';

export const siteConfig = {
  title: 'OpenPapers',
  tagline: 'Store, view, share, search and ask about your household documents on your own server',
  favicon: 'img/favicon.svg',
  logo: 'img/logo.svg',

  // GitHub Pages deployment target.
  organizationName: new URL(githubRepo).pathname.split('/')[1],
  projectName: 'OpenPapers',
  url: 'https://davidamacey.github.io',
  baseUrl: '/OpenPapers/',

  githubRepo,
  editUrlBase: `${githubRepo}/tree/main/docs-site/`,

  license: 'AGPL-3.0-or-later',
  copyrightHolder: 'OpenPapers contributors',

  // Hero walkthrough GIF. Set to null to hide it.
  heroDemo: null as {src: string; alt: string} | null,

  siblingProjects: [
    {
      label: 'OpenTranscribe',
      href: 'https://github.com/attevon-llc/OpenTranscribe',
      docs: 'https://docs.opentranscribe.app',
      description: 'Self-hosted transcription.',
    },
    {
      label: 'OpenProcessor',
      href: 'https://github.com/davidamacey/OpenProcessor',
      docs: 'https://davidamacey.github.io/OpenProcessor/',
      description: 'Self-hosted visual AI. OpenPapers can use it for OCR.',
    },
    {
      label: 'OpenAudio',
      href: 'https://github.com/davidamacey/OpenAudio',
      docs: 'https://davidamacey.github.io/OpenAudio/',
      description: 'Self-hosted audio analysis.',
    },
  ],

  announcementBar: {
    id: 'early-release',
    content:
      'OpenPapers 0.1 is an early release for one household on a trusted network. ' +
      '<a href="/OpenPapers/docs/architecture/security">Read the security notes</a>.',
    backgroundColor: '#1d2030',
    textColor: '#dcd7ff',
  },

  // Landing-page quick start (rendered by src/components/QuickStart).
  quickStart: {
    intro:
      'On a server with Docker, without the rest of the suite (Docling and Tika run on the CPU), ' +
      'then open http://localhost:5873 and make the first account.',
    command:
      'git clone https://github.com/davidamacey/OpenPapers.git && cd OpenPapers\n' +
      'cp .env.example .env && scripts/make_secrets.sh\n' +
      'mkdir -p models store/staging backups && scripts/fetch_embed_model.sh\n' +
      'docker network create run_openwebui_oi_net\n' +
      'docker compose -f docker-compose.yaml -f compose/extractors.yaml up -d --build',
    guideLabel: 'Full install guide',
    guidePath: '/docs/getting-started/install',
  },

  // The "How it works" section's closing link.
  howItWorksMore: {
    prefix: 'Follow one file through the app in',
    label: 'the processing pipeline',
    to: '/docs/architecture/pipeline',
  },

  navbar: {
    title: 'OpenPapers',
    items: [
      {to: '/docs/intro', position: 'left' as const, label: 'Docs'},
      {to: '/docs/using/library', position: 'left' as const, label: 'User guide'},
      {to: '/docs/reference/api', position: 'left' as const, label: 'API'},
      {to: '/docs/architecture/overview', position: 'left' as const, label: 'Architecture'},
      {href: githubRepo, position: 'right' as const, label: 'GitHub'},
    ],
  },

  footerLinkGroups: [
    {
      title: 'Documentation',
      items: [
        {label: 'Getting started', to: '/docs/getting-started/install'},
        {label: 'User guide', to: '/docs/using/library'},
        {label: 'Configuration', to: '/docs/reference/configuration'},
        {label: 'Operations', to: '/docs/operations/troubleshooting'},
        {label: 'API reference', to: '/docs/reference/api'},
      ],
    },
    {
      title: 'Project',
      items: [
        {label: 'GitHub issues', href: `${githubRepo}/issues`},
        {label: 'GitHub repository', href: githubRepo},
      ],
    },
    {
      title: 'Related projects',
      items: [
        {label: 'OpenTranscribe', href: 'https://docs.opentranscribe.app'},
        {label: 'OpenProcessor', href: 'https://davidamacey.github.io/OpenProcessor/'},
        {label: 'OpenAudio', href: 'https://davidamacey.github.io/OpenAudio/'},
      ],
    },
  ] satisfies SiteLinkGroup[],
};

export type SiteConfig = typeof siteConfig;
