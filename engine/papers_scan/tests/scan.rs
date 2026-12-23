//! A scan of a real folder, then of the same folder changed.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fs;
    use std::path::Path;

    use papers_core::contract::{Change, ScanEntry};
    use papers_scan::{Include, Manifest, read_manifest, scan};

    fn as_manifest(entries: &[ScanEntry]) -> Result<Manifest, Box<dyn Error>> {
        let mut lines = String::new();
        for entry in entries {
            lines.push_str(&serde_json::to_string(entry)?);
            lines.push('\n');
        }
        Ok(read_manifest(lines.as_bytes())?)
    }

    fn summary(entries: &[ScanEntry]) -> Vec<(&str, Change, bool)> {
        entries
            .iter()
            .map(|e| (e.rel_path.as_str(), e.change, e.sha256.is_some()))
            .collect()
    }

    fn write(root: &Path, rel: &str, content: &str) -> std::io::Result<()> {
        let path = root.join(rel);
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent)?;
        }
        fs::write(path, content)
    }

    #[test]
    fn a_second_scan_reports_what_changed_and_reads_only_that() -> Result<(), Box<dyn Error>> {
        let dir = tempfile::tempdir()?;
        let outside = tempfile::tempdir()?;
        write(outside.path(), "secret.txt", "outside")?;
        for rel in ["a.txt", "sub/b.txt", "sub/c.txt", ".hidden/d.txt"] {
            write(dir.path(), rel, "one")?;
        }
        std::os::unix::fs::symlink(outside.path(), dir.path().join("link"))?;

        let first = scan(dir.path(), &Manifest::new(), &Include::default())?;

        assert_eq!(
            summary(&first),
            [
                ("a.txt", Change::New, true),
                ("sub/b.txt", Change::New, true),
                ("sub/c.txt", Change::New, true),
            ]
        );
        write(dir.path(), "a.txt", "longer")?;
        fs::remove_file(dir.path().join("sub/b.txt"))?;
        let second = scan(dir.path(), &as_manifest(&first)?, &Include::default())?;

        assert_eq!(
            summary(&second),
            [
                ("a.txt", Change::Modified, true),
                ("sub/b.txt", Change::Removed, false),
                ("sub/c.txt", Change::Unchanged, true),
            ]
        );
        Ok(())
    }

    #[test]
    fn an_emptied_folder_is_an_error_and_not_a_removal_of_everything() -> Result<(), Box<dyn Error>>
    {
        let dir = tempfile::tempdir()?;
        write(dir.path(), "a.txt", "one")?;
        let first = scan(dir.path(), &Manifest::new(), &Include::default())?;
        fs::remove_file(dir.path().join("a.txt"))?;

        let answer = scan(dir.path(), &as_manifest(&first)?, &Include::default());

        assert_eq!(answer.err().map(|e| e.exit_code()), Some(5));
        Ok(())
    }
}
