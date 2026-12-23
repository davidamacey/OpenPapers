//! Writing an input into the store: stream to `staging/` while hashing, then rename into `blobs/`.
//!
//! A process killed half way leaves only a staging file. Its lock dies with the process, so the next
//! call removes it.

use std::fs::{self, OpenOptions, Permissions};
use std::io::{self, Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::time::Duration;

use papers_core::{EngineError, RefusalCode, Result, Sha256Hex};
use sha2::{Digest, Sha256};
use tempfile::NamedTempFile;

use crate::atomic::{parent_of, sync_dir};
use crate::{BUFFER, Store};

/// The engine's own staging files; the API's uploads are `<uuid>.part` and are never touched.
const STAGING_PREFIX: &str = ".engine-";
/// Younger files may belong to a call that has not locked its file yet.
const STALE_AFTER: Duration = Duration::from_secs(60);
/// Blobs are never changed (plan section 8).
const BLOB_MODE: u32 = 0o444;

/// An input written to `staging/`, not yet a blob. Dropping it removes the file.
#[derive(Debug)]
pub struct Staged {
    temp: NamedTempFile,
    sha256: Sha256Hex,
    size: u64,
}

/// A blob in the store.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Placed {
    /// Its SHA-256.
    pub sha256: Sha256Hex,
    /// Its size in bytes.
    pub size: u64,
    /// Whether the store already held it.
    pub existed: bool,
    /// Where it is.
    pub path: PathBuf,
}

impl Store {
    /// Copies `input` into `staging/`, refusing more than `max_bytes`, and hashes it on the way.
    /// The input itself is left as it is: a retried stage finds it again.
    ///
    /// # Errors
    ///
    /// `too_large` above `max_bytes`, or an I/O error.
    pub fn stage(&self, mut input: impl Read, max_bytes: u64) -> Result<Staged> {
        let dir = self.staging_dir();
        fs::create_dir_all(&dir).map_err(EngineError::io("create the staging folder"))?;
        remove_stale(&dir);
        let mut temp = tempfile::Builder::new()
            .prefix(STAGING_PREFIX)
            .suffix(".tmp")
            .tempfile_in(&dir)
            .map_err(EngineError::io("create a staging file"))?;
        temp.as_file()
            .lock()
            .map_err(EngineError::io("lock the staging file"))?;

        let mut hasher = Sha256::new();
        let mut size = 0_u64;
        let mut buffer = vec![0_u8; BUFFER];
        loop {
            let read = input
                .read(&mut buffer)
                .map_err(EngineError::io("read the input"))?;
            if read == 0 {
                break;
            }
            size += read as u64;
            if size > max_bytes {
                return Err(RefusalCode::TooLarge.into());
            }
            hasher.update(&buffer[..read]);
            temp.write_all(&buffer[..read])
                .map_err(EngineError::io("write the staging file"))?;
        }
        Ok(Staged {
            temp,
            sha256: Sha256Hex::from_digest(&hasher.finalize()),
            size,
        })
    }
}

impl Staged {
    /// The staging file, to look at the content before it becomes a blob.
    #[must_use]
    pub fn path(&self) -> &Path {
        self.temp.path()
    }

    /// Renames the staging file to its blob name; content the store already holds is dropped.
    ///
    /// # Errors
    ///
    /// An I/O error.
    pub fn place(self, store: &Store) -> Result<Placed> {
        let path = store.blob_path(&self.sha256);
        let (sha256, size) = (self.sha256, self.size);
        let placed = |existed, path| Placed {
            sha256,
            size,
            existed,
            path,
        };
        if path.exists() {
            return Ok(placed(true, path));
        }
        let parent = parent_of(&path)?;
        fs::create_dir_all(parent).map_err(EngineError::io("create a blob folder"))?;
        let file = self.temp.as_file();
        file.set_permissions(Permissions::from_mode(BLOB_MODE))
            .and_then(|()| file.sync_all())
            .map_err(EngineError::io("sync the blob"))?;
        match self.temp.persist_noclobber(&path) {
            Ok(_) => {
                sync_dir(parent)?;
                Ok(placed(false, path))
            }
            Err(error) if error.error.kind() == io::ErrorKind::AlreadyExists => {
                Ok(placed(true, path))
            }
            Err(error) => Err(EngineError::io("place the blob")(error.error)),
        }
    }
}

/// Removes staging files of calls that are gone. Failures are left for the next call.
fn remove_stale(dir: &Path) {
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let ours = entry
            .file_name()
            .to_string_lossy()
            .starts_with(STAGING_PREFIX);
        let old = entry
            .metadata()
            .and_then(|meta| meta.modified())
            .is_ok_and(|time| time.elapsed().is_ok_and(|age| age > STALE_AFTER));
        if !(ours && old) {
            continue;
        }
        let path = entry.path();
        // Write access, because an exclusive lock needs it on NFS.
        let unlocked = OpenOptions::new()
            .read(true)
            .write(true)
            .open(&path)
            .is_ok_and(|file| file.try_lock().is_ok());
        if unlocked && fs::remove_file(&path).is_err() {
            eprintln!("papers-engine: a stale staging file could not be removed");
        }
    }
}

#[cfg(test)]
mod tests {
    use std::fs::{self, File};
    use std::io::{self, Read};
    use std::path::Path;
    use std::time::{Duration, SystemTime};

    use papers_core::{EngineError, RefusalCode};

    use crate::Store;

    /// Gives some bytes and then fails, as a writer killed half way does to the reader.
    struct Broken(bool);

    impl Read for Broken {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            if self.0 {
                return Err(io::Error::other("cut"));
            }
            self.0 = true;
            buf[..4].copy_from_slice(b"half");
            Ok(4)
        }
    }

    fn files_below(dir: &Path) -> io::Result<usize> {
        let mut count = 0;
        if !dir.exists() {
            return Ok(0);
        }
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            if entry.file_type()?.is_dir() {
                count += files_below(&entry.path())?;
            } else {
                count += 1;
            }
        }
        Ok(count)
    }

    #[test]
    fn a_write_cut_off_leaves_no_blob_and_no_staging_file() -> Result<(), Box<dyn std::error::Error>>
    {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());

        let answer = store.stage(Broken(false), 100);

        assert!(answer.is_err());
        assert_eq!(files_below(dir.path())?, 0);
        Ok(())
    }

    #[test]
    fn the_same_content_is_placed_once_and_is_read_only() -> Result<(), Box<dyn std::error::Error>>
    {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());

        let first = store.stage(&b"abc"[..], 3)?.place(&store)?;
        let second = store.stage(&b"abc"[..], 3)?.place(&store)?;

        assert!(!first.existed);
        assert!(second.existed);
        assert_eq!(first.path, second.path);
        assert_eq!(fs::read(&first.path)?, b"abc");
        assert!(fs::metadata(&first.path)?.permissions().readonly());
        assert_eq!(files_below(&store.staging_dir())?, 0);
        Ok(())
    }

    #[test]
    fn an_input_above_the_limit_is_refused() -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());

        let answer = store.stage(&b"abcd"[..], 3);

        assert!(matches!(
            answer,
            Err(EngineError::Refused(RefusalCode::TooLarge))
        ));
        assert_eq!(files_below(dir.path())?, 0);
        Ok(())
    }

    #[test]
    fn the_next_call_removes_the_file_of_a_dead_call_but_not_of_a_live_one()
    -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());
        fs::create_dir_all(store.staging_dir())?;
        let dead = store.staging_dir().join(".engine-dead.tmp");
        let live = store.staging_dir().join(".engine-live.tmp");
        let upload = store.staging_dir().join("upload.part");
        let hour_ago = SystemTime::now() - Duration::from_secs(3600);
        for path in [&dead, &live, &upload] {
            File::create(path)?.set_modified(hour_ago)?;
        }
        let held = File::options().write(true).open(&live)?;
        held.lock()?;

        store.stage(&b"x"[..], 1)?.place(&store)?;

        assert!(!dead.exists());
        assert!(live.exists());
        assert!(upload.exists());
        Ok(())
    }
}
