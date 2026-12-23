//! The commands, apart from `analyze`.

use std::fs::{self, File};
use std::io::{self, BufReader, BufWriter, Write};
use std::path::{Path, PathBuf};

use papers_core::contract::{EngineContract, StoreOutput, VersionOutput};
use papers_core::{EngineError, Limits, Result};
use papers_pdf::PDFIUM_BUILD;
use papers_scan::Include;
use papers_store::{AtomicFile, Store};
use schemars::generate::SchemaSettings;
use serde::Serialize;

use crate::args::{Cli, Command};
use crate::{analyze, bounds, output};

const SCHEMA_FILE: &str = "engine.schema.json";

pub(crate) fn run(cli: Cli) -> Result<()> {
    let limits = Limits::from_env()?;
    let store = cli.store;
    match cli.command {
        Command::Store { input } => {
            bounds::apply(&limits)?;
            output::answer(&keep(&store_in(store)?, &input, &limits)?)
        }
        Command::Analyze {
            sha256,
            recipe,
            source,
        } => {
            bounds::apply(&limits)?;
            let request = analyze::Request {
                sha256: &sha256,
                recipe,
                source,
            };
            output::answer(&analyze::run(&store_in(store)?, &request, &limits)?)
        }
        Command::Mail { sha256 } => {
            bounds::apply(&limits)?;
            let store = store_in(store)?;
            output::answer(&papers_mail::unpack(
                &store,
                &sha256,
                limits.max_input_bytes,
            )?)
        }
        Command::Scan {
            root,
            manifest,
            include,
        } => scan(&root, &manifest, &include.iter().collect()),
        Command::Verify { sha256 } => output::answer(&store_in(store)?.verify(&sha256)?),
        Command::Schema { out } => schema(&out),
        Command::Version => output::answer(&VersionOutput {
            name: "papers-engine".to_owned(),
            version: env!("CARGO_PKG_VERSION").to_owned(),
            pdfium: PDFIUM_BUILD.to_owned(),
        }),
    }
}

/// The store a command needs.
fn store_in(folder: Option<PathBuf>) -> Result<Store> {
    let folder =
        folder.ok_or_else(|| EngineError::BadArguments("--store is required".to_owned()))?;
    if folder.is_dir() {
        Ok(Store::new(folder))
    } else {
        Err(EngineError::BadArguments(
            "the store folder does not exist".to_owned(),
        ))
    }
}

/// `store`: the input becomes a blob unless it must be refused.
fn keep(store: &Store, input: &Path, limits: &Limits) -> Result<StoreOutput> {
    let file = File::open(input)
        .map_err(|_| EngineError::BadArguments("the input cannot be opened".to_owned()))?;
    let staged = store.stage(file, limits.max_input_bytes)?;
    let sniffed = papers_sniff::sniff(staged.path())?;
    papers_sniff::check(staged.path(), &sniffed)?;
    let placed = staged.place(store)?;
    Ok(StoreOutput {
        sha256: placed.sha256.to_string(),
        size: placed.size,
        mime: sniffed.mime,
        kind: sniffed.kind,
        existed: placed.existed,
    })
}

/// `scan`: one line per file.
fn scan(root: &Path, manifest: &Path, include: &Include) -> Result<()> {
    let manifest = File::open(manifest)
        .map_err(|_| EngineError::BadArguments("the manifest cannot be opened".to_owned()))?;
    let manifest = papers_scan::read_manifest(BufReader::new(manifest))?;
    let entries = papers_scan::scan(root, &manifest, include)?;
    let mut out = BufWriter::new(io::stdout().lock());
    for entry in &entries {
        output::line(&mut out, entry)?;
    }
    out.flush().map_err(EngineError::io("write the answer"))
}

#[derive(Serialize)]
struct Written {
    written: Vec<String>,
}

/// `schema`: the JSON Schema of every output, as one file.
fn schema(folder: &Path) -> Result<()> {
    let schema = SchemaSettings::draft2020_12()
        .for_serialize()
        .into_generator()
        .into_root_schema_for::<EngineContract>();
    let mut text = serde_json::to_string_pretty(&schema)
        .map_err(|error| EngineError::internal("write the schema", error))?;
    text.push('\n');
    fs::create_dir_all(folder).map_err(EngineError::io("create the schema folder"))?;
    let path = folder.join(SCHEMA_FILE);
    let mut file = AtomicFile::create(&path)?;
    file.write_all(text.as_bytes())
        .map_err(EngineError::io("write the schema"))?;
    file.commit()?;
    output::answer(&Written {
        written: vec![SCHEMA_FILE.to_owned()],
    })
}
