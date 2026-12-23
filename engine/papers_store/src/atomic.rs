//! A file that appears under its name only when it is complete.

use std::collections::BTreeSet;
use std::fs::{self, File, Permissions};
use std::io::{self, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::thread;

use papers_core::{EngineError, Result};
use tempfile::NamedTempFile;

/// Derived files are read by the API, which may run as another user of the same group.
const DERIVED_MODE: u32 = 0o644;

/// A write that replaces `dest` in one step on [`commit`](AtomicFile::commit) and leaves nothing
/// behind when dropped before.
#[derive(Debug)]
pub struct AtomicFile {
    temp: NamedTempFile,
    dest: PathBuf,
}

impl AtomicFile {
    /// Starts writing `dest`, creating its folder.
    ///
    /// # Errors
    ///
    /// An I/O error creating the folder or the temporary file.
    pub fn create(dest: impl Into<PathBuf>) -> Result<Self> {
        let dest = dest.into();
        let parent = parent_of(&dest)?;
        fs::create_dir_all(parent).map_err(EngineError::io("create a derived folder"))?;
        let temp =
            NamedTempFile::new_in(parent).map_err(EngineError::io("create a derived file"))?;
        Ok(Self { temp, dest })
    }

    /// Syncs the content and renames it to its name.
    ///
    /// # Errors
    ///
    /// An I/O error syncing or renaming.
    pub fn commit(self) -> Result<()> {
        self.temp
            .as_file()
            .sync_all()
            .map_err(EngineError::io("sync a derived file"))?;
        let dir = parent_of(&self.dest)?.to_path_buf();
        self.publish()?;
        sync_dir(&dir)
    }

    /// Renames the content to its name without waiting for the disk, for a caller that writes many
    /// files and makes them durable together with [`sync_written`].
    ///
    /// # Errors
    ///
    /// An I/O error renaming.
    pub fn publish(self) -> Result<()> {
        self.temp
            .as_file()
            .set_permissions(Permissions::from_mode(DERIVED_MODE))
            .map_err(EngineError::io("set the mode of a derived file"))?;
        self.temp
            .persist(&self.dest)
            .map_err(|error| EngineError::io("place a derived file")(error.error))?;
        Ok(())
    }
}

/// Syncs that run at once: the file system commits their metadata together.
const SYNC_THREADS: usize = 8;

/// Makes [published](AtomicFile::publish) files durable: every file, then each of their folders
/// once.
///
/// # Errors
///
/// An I/O error opening or syncing.
pub fn sync_written(paths: &[PathBuf]) -> Result<()> {
    let share = paths.len().div_ceil(SYNC_THREADS).max(1);
    thread::scope(|scope| {
        // All are started before the first is waited for.
        let mut workers = Vec::with_capacity(SYNC_THREADS);
        for files in paths.chunks(share) {
            workers.push(scope.spawn(move || files.iter().try_for_each(|file| sync_path(file))));
        }
        workers.into_iter().try_for_each(|worker| {
            worker
                .join()
                .map_err(|_| EngineError::Internal("a sync thread panicked".to_owned()))?
        })
    })?;
    let folders: BTreeSet<&Path> = paths.iter().filter_map(|path| path.parent()).collect();
    folders.into_iter().try_for_each(sync_path)
}

impl Write for AtomicFile {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.temp.write(buf)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.temp.flush()
    }
}

/// The folder that holds `path`.
pub(crate) fn parent_of(path: &Path) -> Result<&Path> {
    path.parent()
        .ok_or_else(|| EngineError::Internal("a store path has no folder".to_owned()))
}

fn sync_path(path: &Path) -> Result<()> {
    File::open(path)
        .and_then(|file| file.sync_all())
        .map_err(EngineError::io("sync to disk"))
}

/// Makes a rename in `dir` durable.
pub(crate) fn sync_dir(dir: &Path) -> Result<()> {
    sync_path(dir)
}

#[cfg(test)]
mod tests {
    use std::fs;
    use std::io::Write;

    use super::{AtomicFile, sync_written};

    #[test]
    fn published_files_are_there_and_syncing_a_missing_one_fails()
    -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let written: Vec<_> = (0..20)
            .map(|n| dir.path().join(format!("{}/{n}", n % 3)))
            .collect();
        for path in &written {
            let mut file = AtomicFile::create(path)?;
            file.write_all(b"x")?;
            file.publish()?;
        }

        sync_written(&written)?;

        assert!(written.iter().all(|path| path.is_file()));
        assert!(sync_written(&[dir.path().join("gone")]).is_err());
        Ok(())
    }

    #[test]
    fn a_dropped_write_leaves_neither_the_file_nor_a_temporary_one()
    -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let dest = dir.path().join("a/b.bin");

        {
            let mut file = AtomicFile::create(&dest)?;
            file.write_all(b"half")?;
        }

        assert!(!dest.exists());
        assert_eq!(fs::read_dir(dir.path().join("a"))?.count(), 0);

        let mut file = AtomicFile::create(&dest)?;
        file.write_all(b"whole")?;
        file.commit()?;
        assert_eq!(fs::read(&dest)?, b"whole");
        Ok(())
    }
}
