// Provenance: the shape of OpenSuite's docs-site/sidebars.ts (commit 4752f1a).
import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const category = (label: string, items: string[]) => ({type: 'category' as const, label, items});

const sidebars: SidebarsConfig = {
  docsSidebar: [
    'intro',
    category('Getting started', ['getting-started/install', 'getting-started/secrets']),
    category('Architecture', ['architecture/overview', 'architecture/security']),
    category('Development', ['development/contributing', 'development/testing']),
    category('Reference', ['reference/configuration', 'reference/api']),
  ],
};

export default sidebars;
