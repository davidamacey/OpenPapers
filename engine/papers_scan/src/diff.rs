//! A walk against the manifest.

use std::path::Path;

use papers_core::contract::{Change, ScanEntry};

use crate::Manifest;
use crate::walk::{Include, Stat, Tree};

/// Whether `rel` is `folder` or below it; `""` is the root.
fn within(rel: &str, folder: &str) -> bool {
    folder.is_empty()
        || rel
            .strip_prefix(folder)
            .is_some_and(|rest| rest.is_empty() || rest.starts_with('/'))
}

/// Every file of the tree and every removed one, ordered by path. New and modified files have no
/// hash yet. A manifest entry the scan does not look at is left out: nothing can be said about it.
pub(crate) fn diff(tree: &Tree, manifest: &Manifest, include: &Include) -> Vec<ScanEntry> {
    let present = tree.files.iter().map(|(rel, &Stat { size, mtime })| {
        let (change, sha256) = match manifest.get(rel) {
            None => (Change::New, None),
            Some(old) if old.size == size && old.mtime == mtime && old.sha256.is_some() => {
                (Change::Unchanged, old.sha256.clone())
            }
            Some(_) => (Change::Modified, None),
        };
        ScanEntry {
            rel_path: rel.clone(),
            size,
            mtime,
            sha256,
            change,
        }
    });
    let removed = manifest
        .values()
        .filter(|old| {
            !tree.blind
                && include.takes(Path::new(&old.rel_path))
                && !tree.files.contains_key(&old.rel_path)
                && !tree.unreadable.iter().any(|f| within(&old.rel_path, f))
        })
        .map(|old| ScanEntry {
            rel_path: old.rel_path.clone(),
            size: old.size,
            mtime: old.mtime,
            sha256: None,
            change: Change::Removed,
        });
    let mut entries: Vec<ScanEntry> = present.chain(removed).collect();
    entries.sort_by(|a, b| a.rel_path.cmp(&b.rel_path));
    entries
}

#[cfg(test)]
mod tests {
    use papers_core::contract::Change;

    use super::diff;
    use crate::walk::{Include, Tree};
    use crate::{Manifest, ManifestEntry};

    fn manifest(paths: &[&str]) -> Manifest {
        paths
            .iter()
            .map(|path| {
                let entry = ManifestEntry {
                    rel_path: (*path).to_owned(),
                    size: 1,
                    mtime: 1,
                    sha256: Some("x".to_owned()),
                };
                ((*path).to_owned(), entry)
            })
            .collect()
    }

    fn removed(tree: &Tree, known: &Manifest) -> Vec<String> {
        diff(tree, known, &Include::default())
            .into_iter()
            .filter(|e| e.change == Change::Removed)
            .map(|e| e.rel_path)
            .collect()
    }

    #[test]
    fn nothing_below_an_unreadable_folder_counts_as_removed() {
        let known = manifest(&["a/b", "a/c/d", "ab"]);
        let tree = Tree {
            unreadable: vec!["a".to_owned()],
            ..Tree::default()
        };

        assert_eq!(removed(&tree, &known), ["ab"]);
    }

    #[test]
    fn an_unplaced_error_or_an_unreadable_root_removes_nothing() {
        let known = manifest(&["a", "b"]);
        let blind = Tree {
            blind: true,
            ..Tree::default()
        };
        let root = Tree {
            unreadable: vec![String::new()],
            ..Tree::default()
        };

        assert_eq!(removed(&blind, &known), Vec::<String>::new());
        assert_eq!(removed(&root, &known), Vec::<String>::new());
    }
}
