//! The binary as the worker calls it: exit codes, the JSON on stdout, the hostile corpus and a run
//! killed in the middle of a write.
//!
//! `PDFium` is found through `PAPERS_PDFIUM_DIR` or in `.claude/tmp/pdfium/lib` above this folder
//! (`scripts/fetch_pdfium.sh`). Without it the tests that read PDFs fail: they are never skipped.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fs::{self, File};
    use std::io::{Read, Write};
    use std::path::{Path, PathBuf};
    use std::process::{Command, Output, Stdio};
    use std::time::{Duration, SystemTime};

    use serde_json::Value;
    use tempfile::TempDir;

    fn fixture(name: &str) -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/docs")
            .join(name)
    }

    fn engine() -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_papers-engine"));
        if std::env::var_os("PAPERS_PDFIUM_DIR").is_none() {
            let folder = Path::new(env!("CARGO_MANIFEST_DIR"))
                .ancestors()
                .map(|dir| dir.join(".claude/tmp/pdfium/lib"))
                .find(|dir| dir.is_dir());
            if let Some(folder) = folder {
                command.env("PAPERS_PDFIUM_DIR", folder);
            }
        }
        command
    }

    fn run(store: &TempDir, args: &[&str]) -> std::io::Result<Output> {
        engine()
            .args(args)
            .arg("--store")
            .arg(store.path())
            .output()
    }

    fn json(output: &Output) -> Result<Value, Box<dyn Error>> {
        Ok(serde_json::from_slice(&output.stdout)?)
    }

    /// Stores a file and gives its hash.
    fn put(store: &TempDir, input: &Path) -> Result<String, Box<dyn Error>> {
        let output = engine()
            .arg("store")
            .arg("--store")
            .arg(store.path())
            .arg("--input")
            .arg(input)
            .output()?;
        assert_eq!(output.status.code(), Some(0), "{output:?}");
        let answer = json(&output)?;
        Ok(answer["sha256"].as_str().unwrap_or_default().to_owned())
    }

    fn analyze(store: &TempDir, sha: &str) -> std::io::Result<Output> {
        run(store, &["analyze", "--sha256", sha, "--recipe", "1"])
    }

    fn files_below(folder: &Path) -> Vec<PathBuf> {
        let Ok(entries) = fs::read_dir(folder) else {
            return Vec::new();
        };
        entries
            .flatten()
            .flat_map(|entry| {
                if entry.path().is_dir() {
                    files_below(&entry.path())
                } else {
                    vec![entry.path()]
                }
            })
            .collect()
    }

    #[test]
    fn a_wrong_call_exits_2() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        for args in [
            &["nonsense"][..],
            &["verify", "--sha256", "XYZ"],
            &["store", "--input", "/nonexistent"],
        ] {
            assert_eq!(run(&store, args)?.status.code(), Some(2), "{args:?}");
        }
        let no_store = engine()
            .args(["verify", "--sha256", &"0".repeat(64)])
            .output()?;

        assert_eq!(no_store.status.code(), Some(2));
        Ok(())
    }

    #[test]
    fn files_refused_on_the_way_in_leave_no_blob() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        for (name, code) in [
            ("hostile/truncated.pdf", "truncated"),
            ("hostile/bomb.docx", "bomb"),
        ] {
            let output = engine()
                .arg("store")
                .arg("--store")
                .arg(store.path())
                .arg("--input")
                .arg(fixture(name))
                .output()?;

            assert_eq!(output.status.code(), Some(3), "{name}: {output:?}");
            assert_eq!(json(&output)?["refused"], code, "{name}");
        }

        assert_eq!(files_below(store.path()), Vec::<PathBuf>::new());
        Ok(())
    }

    #[test]
    fn analyze_refuses_a_password_and_too_many_pages() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        for (name, code) in [
            ("hostile/encrypted.pdf", "encrypted"),
            ("hostile/many_pages.pdf", "too_many_pages"),
        ] {
            let sha = put(&store, &fixture(name))?;

            let output = analyze(&store, &sha)?;

            assert_eq!(output.status.code(), Some(3), "{name}: {output:?}");
            assert_eq!(json(&output)?["refused"], code, "{name}");
        }
        Ok(())
    }

    #[test]
    fn a_pdf_is_stored_verified_and_analyzed() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        let sha = put(&store, &fixture("report.pdf"))?;

        let verified = json(&run(&store, &["verify", "--sha256", &sha])?)?;
        let output = analyze(&store, &sha)?;

        assert_eq!(verified["ok"], true);
        assert_eq!(output.status.code(), Some(0), "{output:?}");
        let answer = json(&output)?;
        assert_eq!(answer["pages"].as_array().map(Vec::len), Some(8));
        assert_eq!(answer["pages"][2]["has_text"], true);
        assert!(answer["phash"].is_i64());
        assert_eq!(answer["minhash"].as_array().map(Vec::len), Some(128));
        let recipe = store.path().join("derived").join(&sha).join("r1");
        assert!(recipe.join("pages/8.jpg").is_file());
        assert!(recipe.join("thumbs/8.jpg").is_file());
        let packed = File::open(recipe.join("geometry.json.zst"))?;
        let mut geometry = String::new();
        zstd::Decoder::new(packed)?.read_to_string(&mut geometry)?;
        let geometry: Value = serde_json::from_str(&geometry)?;
        assert!(geometry["pages"][2].to_string().contains("Garden"));
        Ok(())
    }

    #[test]
    fn a_photo_is_one_page_with_a_hash() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        let sha = put(&store, &fixture("receipt.jpg"))?;

        let output = analyze(&store, &sha)?;

        assert_eq!(output.status.code(), Some(0), "{output:?}");
        let answer = json(&output)?;
        assert_eq!(answer["pages"].as_array().map(Vec::len), Some(1));
        assert_eq!(answer["pages"][0]["has_text"], false);
        assert!(answer["phash"].is_i64());
        // A picture has no text to compare.
        assert_eq!(answer.get("minhash"), Some(&Value::Null));
        Ok(())
    }

    #[test]
    fn sheet_writes_the_grid_beside_the_other_derived_files() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        let sha = put(&store, &fixture("budget.xlsx"))?;

        let output = run(&store, &["sheet", "--sha256", &sha, "--recipe", "1"])?;

        assert_eq!(output.status.code(), Some(0), "{output:?}");
        let name = format!("derived/{sha}/r1/sheet.json");
        assert_eq!(json(&output)?["derived"], serde_json::json!([name]));
        let grid: Value = serde_json::from_slice(&fs::read(store.path().join(name))?)?;
        assert_eq!(grid["sheets"][0]["name"], "Budget");
        assert_eq!(
            grid["sheets"][0]["rows"][1],
            serde_json::json!(["Groceries", "620"])
        );
        Ok(())
    }

    #[test]
    fn sheet_refuses_what_is_no_spreadsheet() -> Result<(), Box<dyn Error>> {
        let store = tempfile::tempdir()?;
        let sha = put(&store, &fixture("report.pdf"))?;

        let output = run(&store, &["sheet", "--sha256", &sha, "--recipe", "1"])?;

        assert_eq!(output.status.code(), Some(3), "{output:?}");
        assert_eq!(json(&output)?["refused"], "unreadable");
        Ok(())
    }

    #[test]
    fn scan_writes_one_line_per_file() -> Result<(), Box<dyn Error>> {
        let library = tempfile::tempdir()?;
        fs::write(library.path().join("a.txt"), "a")?;
        fs::write(library.path().join("b.txt"), "b")?;
        let manifest = tempfile::NamedTempFile::new()?;

        let output = engine()
            .arg("scan")
            .arg("--root")
            .arg(library.path())
            .arg("--manifest")
            .arg(manifest.path())
            .output()?;

        assert_eq!(output.status.code(), Some(0), "{output:?}");
        let lines = String::from_utf8(output.stdout)?;
        let names: Vec<Value> = lines
            .lines()
            .map(|line| Ok(serde_json::from_str::<Value>(line)?["rel_path"].clone()))
            .collect::<Result<_, serde_json::Error>>()?;
        assert_eq!(names, ["a.txt", "b.txt"]);
        Ok(())
    }

    /// The exit code and the (path, change) of each line of a scan.
    type Scanned = (Option<i32>, Vec<(String, String)>);

    /// Scans with `--include` against a manifest of these paths.
    fn scan_listed(root: &Path, include: &str, known: &[&str]) -> Result<Scanned, Box<dyn Error>> {
        let mut manifest = tempfile::NamedTempFile::new()?;
        for path in known {
            let line = serde_json::json!({"rel_path": path, "size": 1, "mtime": 1, "sha256": "x"});
            writeln!(manifest, "{line}")?;
        }
        let output = engine()
            .arg("scan")
            .arg("--root")
            .arg(root)
            .arg("--manifest")
            .arg(manifest.path())
            .arg("--include")
            .arg(include)
            .output()?;
        let found = String::from_utf8(output.stdout)?
            .lines()
            .map(|line| {
                let entry: Value = serde_json::from_str(line)?;
                let field = |name: &str| entry[name].as_str().unwrap_or_default().to_owned();
                Ok((field("rel_path"), field("change")))
            })
            .collect::<Result<_, serde_json::Error>>()?;
        Ok((output.status.code(), found))
    }

    fn pairs(found: &[(String, String)]) -> Vec<(&str, &str)> {
        found
            .iter()
            .map(|(a, b)| (a.as_str(), b.as_str()))
            .collect()
    }

    #[test]
    fn scan_looks_only_at_the_listed_extensions() -> Result<(), Box<dyn Error>> {
        let library = tempfile::tempdir()?;
        for name in ["a.txt", "b.PDF", "c.bin", "noextension"] {
            fs::write(library.path().join(name), "x")?;
        }

        let known = ["gone.bin", "gone.txt"];
        let (code, found) = scan_listed(library.path(), "txt,Pdf", &known)?;

        assert_eq!(code, Some(0));
        // What the list leaves out is neither hashed nor reported, gone or not.
        assert_eq!(
            pairs(&found),
            [("a.txt", "new"), ("b.PDF", "new"), ("gone.txt", "removed")]
        );
        Ok(())
    }

    #[test]
    fn a_folder_of_unlisted_files_is_not_an_emptied_folder() -> Result<(), Box<dyn Error>> {
        let library = tempfile::tempdir()?;
        fs::write(library.path().join("c.bin"), "x")?;

        let (code, found) = scan_listed(library.path(), "txt", &["gone.txt"])?;

        assert_eq!(code, Some(0));
        assert_eq!(pairs(&found), [("gone.txt", "removed")]);
        Ok(())
    }

    #[test]
    fn an_include_list_with_an_empty_entry_is_a_bad_argument() -> Result<(), Box<dyn Error>> {
        let library = tempfile::tempdir()?;

        let (code, found) = scan_listed(library.path(), "txt,", &[])?;

        assert_eq!((code, found), (Some(2), Vec::new()));
        Ok(())
    }

    #[test]
    fn the_schema_names_every_answer() -> Result<(), Box<dyn Error>> {
        let out = tempfile::tempdir()?;

        let status = engine()
            .arg("schema")
            .arg("--out")
            .arg(out.path())
            .stdout(Stdio::null())
            .status()?;

        assert!(status.success());
        let schema: Value =
            serde_json::from_slice(&fs::read(out.path().join("engine.schema.json"))?)?;
        for name in [
            "StoreOutput",
            "AnalyzeOutput",
            "MailOutput",
            "ScanEntry",
            "VerifyOutput",
            "VersionOutput",
            "Refusal",
            "LimitHit",
            "Geometry",
        ] {
            assert!(schema["$defs"][name].is_object(), "{name}");
        }
        Ok(())
    }

    /// A `store` run reading from a pipe this test writes.
    struct Piped {
        store: TempDir,
        pipe: PathBuf,
        _folder: TempDir,
    }

    impl Piped {
        fn new() -> Result<Self, Box<dyn Error>> {
            let folder = tempfile::tempdir()?;
            let pipe = folder.path().join("input");
            assert!(Command::new("mkfifo").arg(&pipe).status()?.success());
            Ok(Self {
                store: tempfile::tempdir()?,
                pipe,
                _folder: folder,
            })
        }

        fn command(&self) -> Command {
            let mut command = engine();
            command
                .arg("store")
                .arg("--store")
                .arg(self.store.path())
                .arg("--input")
                .arg(&self.pipe)
                .stdout(Stdio::piped());
            command
        }
    }

    #[test]
    fn a_run_killed_mid_write_leaves_no_blob_and_the_next_one_cleans_up()
    -> Result<(), Box<dyn Error>> {
        let piped = Piped::new()?;
        let mut child = piped.command().spawn()?;
        // Opening waits for the engine to open the other end.
        let mut writer = File::options().write(true).open(&piped.pipe)?;
        // Far more than a pipe holds, so the engine has read and staged most of it on return.
        writer.write_all(&vec![b'a'; 8 * 1024 * 1024])?;

        child.kill()?;
        child.wait()?;
        drop(writer);

        let left = files_below(&piped.store.path().join("staging"));
        assert_eq!(left.len(), 1, "{left:?}");
        assert_eq!(
            files_below(&piped.store.path().join("blobs")),
            Vec::<PathBuf>::new()
        );

        // Only a file nobody has written for a while is taken for abandoned.
        File::options()
            .write(true)
            .open(&left[0])?
            .set_modified(SystemTime::now() - Duration::from_secs(600))?;
        put(&piped.store, &fixture("notes.md"))?;

        assert_eq!(
            files_below(&piped.store.path().join("staging")),
            Vec::<PathBuf>::new()
        );
        assert_eq!(files_below(&piped.store.path().join("blobs")).len(), 1);
        Ok(())
    }

    #[test]
    fn a_run_past_its_time_exits_4() -> Result<(), Box<dyn Error>> {
        let piped = Piped::new()?;
        let child = piped
            .command()
            .env("OPENPAPERS_ENGINE_TIMEOUT_S", "1")
            .spawn()?;
        // Nothing is written, so the engine waits until its time is up.
        let writer = File::options().write(true).open(&piped.pipe)?;

        let output = child.wait_with_output()?;
        drop(writer);

        assert_eq!(output.status.code(), Some(4), "{output:?}");
        assert_eq!(json(&output)?["limit"], "time");
        Ok(())
    }
}
