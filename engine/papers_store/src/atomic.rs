//! A file that appears under its name only when it is complete.

use std::fs::{self, File, Permissions};
use std::io::{self, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};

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
        let file = self.temp.as_file();
        file.set_permissions(Permissions::from_mode(DERIVED_MODE))
            .and_then(|()| file.sync_all())
            .map_err(EngineError::io("sync a derived file"))?;
        self.temp
            .persist(&self.dest)
            .map_err(|error| EngineError::io("place a derived file")(error.error))?;
        sync_dir(parent_of(&self.dest)?)
    }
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

/// Makes a rename in `dir` durable.
pub(crate) fn sync_dir(dir: &Path) -> Result<()> {
    File::open(dir)
        .and_then(|dir| dir.sync_all())
        .map_err(EngineError::io("sync a folder"))
}

#[cfg(test)]
mod tests {
    use std::fs;
    use std::io::Write;

    use super::AtomicFile;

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
