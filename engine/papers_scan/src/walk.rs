//! The files below a folder, and the places that could not be read.

use std::collections::BTreeMap;
use std::ffi::OsStr;
use std::path::Path;
use std::sync::mpsc;
use std::time::{SystemTime, UNIX_EPOCH};

use ignore::{DirEntry, Error, WalkBuilder, WalkState};

/// Size and modification time of one file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct Stat {
    pub(crate) size: u64,
    pub(crate) mtime: i64,
}

/// The extensions a scan looks at, matched without regard to ASCII case; none given is every file.
#[derive(Debug, Clone, Default)]
pub struct Include(Vec<String>);

impl<S: AsRef<str>> FromIterator<S> for Include {
    fn from_iter<I: IntoIterator<Item = S>>(extensions: I) -> Self {
        Self(
            extensions
                .into_iter()
                .map(|e| e.as_ref().to_owned())
                .collect(),
        )
    }
}

impl Include {
    pub(crate) fn takes(&self, path: &Path) -> bool {
        self.0.is_empty()
            || path
                .extension()
                .and_then(OsStr::to_str)
                .is_some_and(|extension| {
                    self.0
                        .iter()
                        .any(|wanted| wanted.eq_ignore_ascii_case(extension))
                })
    }
}

/// What a walk saw.
#[derive(Debug, Default)]
pub(crate) struct Tree {
    /// The files the scan looks at, by path below the root.
    pub(crate) files: BTreeMap<String, Stat>,
    /// There are files it does not look at.
    pub(crate) passed_over: bool,
    /// Paths below the root that could not be read; `""` is the root itself.
    pub(crate) unreadable: Vec<String>,
    /// Something could not be read and it is not known where.
    pub(crate) blind: bool,
}

pub(crate) fn walk(root: &Path, threads: usize, include: &Include) -> Tree {
    let (sender, receiver) = mpsc::channel();
    WalkBuilder::new(root)
        .standard_filters(false)
        .hidden(true)
        .follow_links(false)
        .threads(threads)
        .build_parallel()
        .run(|| {
            let sender = sender.clone();
            Box::new(move |found: Result<DirEntry, Error>| {
                // The receiver outlives the walk.
                let _ = sender.send(found.map(|entry| {
                    let file = entry.file_type().is_some_and(|kind| kind.is_file());
                    let stat = file.then(|| stat(&entry));
                    (entry.into_path(), stat)
                }));
                WalkState::Continue
            })
        });
    drop(sender);

    let mut tree = Tree::default();
    let mut unnamed = 0_usize;
    for found in receiver {
        match found {
            Ok((_, None)) => {}
            Ok((path, Some(_))) if !include.takes(&path) => tree.passed_over = true,
            Ok((path, Some(stat))) => match (below(root, &path), stat) {
                (Some(rel), Some(stat)) => {
                    tree.files.insert(rel, stat);
                }
                (Some(rel), None) => tree.unreadable.push(rel),
                (None, _) => unnamed += 1,
            },
            Err(error) => match error_path(&error).and_then(|path| below(root, path)) {
                Some(rel) => tree.unreadable.push(rel),
                None => tree.blind = true,
            },
        }
    }
    if unnamed > 0 {
        eprintln!("papers-engine: {unnamed} files with names that are not UTF-8 were left out");
    }
    if tree.blind || !tree.unreadable.is_empty() {
        eprintln!("papers-engine: part of the folder could not be read");
    }
    tree
}

fn stat(entry: &DirEntry) -> Option<Stat> {
    let meta = entry.metadata().ok()?;
    Some(Stat {
        size: meta.len(),
        mtime: seconds(meta.modified().ok()?),
    })
}

fn seconds(time: SystemTime) -> i64 {
    match time.duration_since(UNIX_EPOCH) {
        Ok(after) => after.as_secs() as i64,
        Err(before) => -(before.duration().as_secs() as i64),
    }
}

fn below(root: &Path, path: &Path) -> Option<String> {
    path.strip_prefix(root).ok()?.to_str().map(str::to_owned)
}

fn error_path(error: &Error) -> Option<&Path> {
    match error {
        Error::WithPath { path, .. } => Some(path),
        Error::WithDepth { err, .. } | Error::WithLineNumber { err, .. } => error_path(err),
        _ => None,
    }
}
