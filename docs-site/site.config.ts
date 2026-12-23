/** Every project-specific value of the docs site; docusaurus.config.ts reads them from here. */

const githubRepo = 'https://github.com/davidamacey/OpenPapers';

export const siteConfig = {
  title: 'OpenPapers',
  tagline: 'Store, view, share, search and ask about your household documents on your own server',
  favicon: 'img/favicon.svg',

  // GitHub Pages deployment target.
  organizationName: new URL(githubRepo).pathname.split('/')[1],
  projectName: 'OpenPapers',
  url: 'https://davidamacey.github.io',
  baseUrl: '/OpenPapers/',

  githubRepo,
  editUrlBase: `${githubRepo}/tree/main/docs-site/`,

  license: 'AGPL-3.0-or-later',
  copyrightHolder: 'OpenPapers contributors',
};
