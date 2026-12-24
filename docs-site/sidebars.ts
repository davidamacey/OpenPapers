// Provenance: the shape of OpenSuite's docs-site/sidebars.ts (commit 4752f1a).
import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const category = (label: string, items: string[]) => ({type: 'category' as const, label, items});

const sidebars: SidebarsConfig = {
  docsSidebar: [
    'intro',
    category('Getting started', [
      'getting-started/requirements',
      'getting-started/install',
      'getting-started/first-run',
      'getting-started/configuration',
      'getting-started/secrets',
      'getting-started/upgrading',
    ]),
    category('Using', [
      'using/library',
      'using/upload',
      'using/viewer',
      'using/search',
      'using/ask',
      'using/links',
      'using/tags',
      'using/trash-and-versions',
    ]),
    category('Sources', [
      'sources/uploads',
      'sources/library-folders',
      'sources/scanner-folder',
      'sources/email',
    ]),
    category('Suite', ['suite/hearth-tool']),
    category('Architecture', [
      'architecture/overview',
      'architecture/pipeline',
      'architecture/engine',
      'architecture/data-model',
      'architecture/search-and-ask',
      'architecture/security',
      'architecture/privacy',
    ]),
    category('Operations', [
      'operations/backup-restore',
      'operations/monitoring',
      'operations/troubleshooting',
      'operations/gpu',
      'operations/disk',
    ]),
    category('Development', [
      'development/contributing',
      'development/testing',
      'development/contract',
      'development/engine',
      'development/lanes',
      'development/releasing',
    ]),
    category('Reference', ['reference/configuration', 'reference/api']),
  ],
};

export default sidebars;
