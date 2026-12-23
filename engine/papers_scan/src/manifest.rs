//! What the last scan saw, as NDJSON lines with `rel_path`, `size`, `mtime` and `sha256`: the
//! lines a scan writes are a manifest of the next one.

use std::collections::HashMap;
use std::io::BufRead;

use papers_core::{EngineError, Result};
use serde::Deserialize;

/// One file of the last scan.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ManifestEntry {
    /// Path below the scanned folder.
    pub rel_path: String,
    /// Size in bytes.
    pub size: u64,
    /// Modification time in seconds since 1970.
    pub mtime: i64,
    /// Content hash, if it was read.
    #[serde(default)]
    pub sha256: Option<String>,
}

/// The last scan, by path.
pub type Manifest = HashMap<String, ManifestEntry>;

/// Reads NDJSON; empty lines and fields the manifest does not use are ignored.
///
/// # Errors
///
/// Bad arguments for a line that is no entry, or an I/O error.
pub fn read(input: impl BufRead) -> Result<Manifest> {
    let mut manifest = Manifest::new();
    for line in input.lines() {
        let line = line.map_err(EngineError::io("read the manifest"))?;
        if line.trim().is_empty() {
            continue;
        }
        let entry: ManifestEntry = serde_json::from_str(&line).map_err(|_| {
            EngineError::BadArguments("a manifest line is not a manifest entry".to_owned())
        })?;
        manifest.insert(entry.rel_path.clone(), entry);
    }
    Ok(manifest)
}

#[cfg(test)]
mod tests {
    use super::read;

    #[test]
    fn the_lines_of_a_scan_are_read_back() {
        let lines = "{\"rel_path\":\"a\",\"size\":1,\"mtime\":2,\"sha256\":null,\
                     \"change\":\"new\"}\n\n";

        let manifest = read(lines.as_bytes()).ok();

        assert_eq!(manifest.map(|m| m.len()), Some(1));
        assert!(read(&b"not json\n"[..]).is_err());
    }
}
