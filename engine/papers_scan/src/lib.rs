//! Walking a library folder and reporting what changed against a manifest.
//!
//! A file whose size and modification time match the manifest is not read. Hidden files are left
//! out and symbolic links are not followed, so nothing outside the folder is reached. With a list of
//! extensions, other files are neither read nor reported. A file is
//! reported as removed only when the walk could see that it is gone: nothing below a folder that
//! could not be read counts as removed, and a folder that is suddenly empty (a disk that is not
//! mounted) is an error.

#![forbid(unsafe_code)]

mod diff;
mod manifest;
mod walk;

use std::fs::File;
use std::path::Path;

use papers_core::contract::{Change, ScanEntry};
use papers_core::{EngineError, Result};
use papers_store::hash_reader;
use rayon::ThreadPoolBuilder;
use rayon::iter::{IntoParallelIterator, ParallelIterator};

pub use manifest::{Manifest, ManifestEntry, read as read_manifest};
pub use walk::Include;

/// Threads for walking and hashing: a network folder gains little beyond this, and each thread
/// reserves address space.
const MAX_THREADS: usize = 8;

/// Every file below `root` that `include` takes and every such file of the manifest that is gone,
/// ordered by path.
///
/// # Errors
///
/// Bad arguments when `root` is no readable folder; an internal error when it holds no file at all
/// although the manifest does, or when the thread pool cannot start.
pub fn scan(root: &Path, manifest: &Manifest, include: &Include) -> Result<Vec<ScanEntry>> {
    if !root.is_dir() {
        return Err(EngineError::BadArguments(
            "the scan root is not a folder".to_owned(),
        ));
    }
    let threads = std::thread::available_parallelism()
        .map_or(1, std::num::NonZeroUsize::get)
        .min(MAX_THREADS);
    let tree = walk::walk(root, threads, include);
    if tree.files.is_empty() && !tree.passed_over && !manifest.is_empty() {
        return Err(EngineError::Internal(
            "the scan root is empty but the manifest is not".to_owned(),
        ));
    }
    let entries = diff::diff(&tree, manifest, include);
    let pool = ThreadPoolBuilder::new()
        .num_threads(threads)
        .build()
        .map_err(|error| EngineError::internal("start the hashing threads", error))?;
    Ok(pool.install(|| {
        entries
            .into_par_iter()
            .map(|entry| hashed(root, entry))
            .collect()
    }))
}

/// Fills in the hash of a new or modified file; a file that cannot be read keeps none, and the next
/// scan tries again.
fn hashed(root: &Path, mut entry: ScanEntry) -> ScanEntry {
    if matches!(entry.change, Change::New | Change::Modified) {
        match File::open(root.join(&entry.rel_path))
            .map_err(EngineError::io("open a scanned file"))
            .and_then(hash_reader)
        {
            Ok((sha, _)) => entry.sha256 = Some(sha.to_string()),
            Err(error) => eprintln!("papers-engine: {error}"),
        }
    }
    entry
}
