//! The content-addressed store: streaming SHA-256, atomic placement and verification.
//!
//! The layout is `docs/design/00_plan.md` section 8. A blob appears under its name only when it is
//! complete: it is written to `staging/`, synced, and renamed into place.

#![forbid(unsafe_code)]

mod atomic;
mod place;

use std::fs::File;
use std::io::{self, Read};
use std::path::{Path, PathBuf};

use papers_core::contract::VerifyOutput;
use papers_core::{EngineError, Result, Sha256Hex};
use sha2::{Digest, Sha256};

pub use atomic::{AtomicFile, sync_written};
pub use place::{Placed, Staged};

const BUFFER: usize = 1024 * 1024;

/// A store folder.
#[derive(Debug, Clone)]
pub struct Store {
    root: PathBuf,
}

impl Store {
    /// The store in `root`.
    pub fn new(root: impl Into<PathBuf>) -> Self {
        Self { root: root.into() }
    }

    /// The store folder.
    #[must_use]
    pub fn root(&self) -> &Path {
        &self.root
    }

    /// Where uploads and unfinished writes are.
    #[must_use]
    pub fn staging_dir(&self) -> PathBuf {
        self.root.join("staging")
    }

    /// Where the blob of `sha` is.
    #[must_use]
    pub fn blob_path(&self, sha: &Sha256Hex) -> PathBuf {
        let text = sha.as_str();
        self.root
            .join("blobs/sha256")
            .join(&text[..2])
            .join(&text[2..4])
            .join(text)
    }

    /// The folder of everything derived from `sha`.
    #[must_use]
    pub fn derived_base(&self, sha: &Sha256Hex) -> PathBuf {
        self.root.join("derived").join(sha.as_str())
    }

    /// The folder of the files derived from `sha` by one processing recipe.
    #[must_use]
    pub fn derived_dir(&self, sha: &Sha256Hex, recipe: u16) -> PathBuf {
        self.derived_base(sha).join(format!("r{recipe}"))
    }

    /// `path` relative to the store folder, as the engine's answers name files.
    #[must_use]
    pub fn relative(&self, path: &Path) -> String {
        path.strip_prefix(&self.root)
            .unwrap_or(path)
            .to_string_lossy()
            .into_owned()
    }

    /// Whether the blob of `sha` still has the content its name says.
    ///
    /// # Errors
    ///
    /// An I/O error other than the blob not being there.
    pub fn verify(&self, sha: &Sha256Hex) -> Result<VerifyOutput> {
        let (present, ok) = match File::open(self.blob_path(sha)) {
            Ok(file) => (true, hash_reader(file)?.0 == *sha),
            Err(error) if error.kind() == io::ErrorKind::NotFound => (false, false),
            Err(error) => return Err(EngineError::io("open the blob")(error)),
        };
        Ok(VerifyOutput {
            sha256: sha.to_string(),
            present,
            ok,
        })
    }
}

/// The SHA-256 and length of everything `input` gives, read in blocks.
///
/// # Errors
///
/// An I/O error while reading.
pub fn hash_reader(mut input: impl Read) -> Result<(Sha256Hex, u64)> {
    let mut hasher = Sha256::new();
    let mut size = 0_u64;
    let mut buffer = vec![0_u8; BUFFER];
    loop {
        let read = input
            .read(&mut buffer)
            .map_err(EngineError::io("read the file"))?;
        if read == 0 {
            break;
        }
        size += read as u64;
        hasher.update(&buffer[..read]);
    }
    Ok((Sha256Hex::from_digest(&hasher.finalize()), size))
}

/// The SHA-256 and size of a file.
///
/// # Errors
///
/// An I/O error while opening or reading.
pub fn hash_file(path: &Path) -> Result<(Sha256Hex, u64)> {
    hash_reader(File::open(path).map_err(EngineError::io("open the file"))?)
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::{Store, hash_reader};

    /// SHA-256 of `abc`, FIPS 180-2 appendix B.1.
    const ABC: &str = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

    #[test]
    fn a_hash_is_the_sha256_of_the_bytes() {
        let answer = hash_reader(&b"abc"[..]).ok();

        assert_eq!(
            answer.map(|(sha, size)| (sha.to_string(), size)),
            Some((ABC.to_owned(), 3))
        );
    }

    #[test]
    fn a_blob_is_laid_out_by_its_first_two_bytes() {
        let store = Store::new("/s");
        let sha = ABC.parse().ok();

        let path = sha.map(|sha| store.blob_path(&sha));

        assert_eq!(path, Some(format!("/s/blobs/sha256/ba/78/{ABC}").into()));
    }

    #[test]
    fn verify_tells_a_changed_blob_from_a_whole_one() -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());
        let placed = store.stage(&b"abc"[..], 10)?.place(&store)?;

        assert!(store.verify(&placed.sha256)?.ok);

        let mut permissions = fs::metadata(&placed.path)?.permissions();
        std::os::unix::fs::PermissionsExt::set_mode(&mut permissions, 0o644);
        fs::set_permissions(&placed.path, permissions)?;
        fs::write(&placed.path, b"abd")?;
        let changed = store.verify(&placed.sha256)?;

        assert!(changed.present);
        assert!(!changed.ok);
        fs::remove_file(&placed.path)?;
        assert!(!store.verify(&placed.sha256)?.present);
        Ok(())
    }
}
