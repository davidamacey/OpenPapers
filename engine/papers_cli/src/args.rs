//! The command line.

use std::path::PathBuf;

use clap::builder::NonEmptyStringValueParser;
use clap::{Parser, Subcommand, ValueEnum};
use papers_core::Sha256Hex;

/// The `OpenPapers` document engine.
#[derive(Debug, Parser)]
#[command(name = "papers-engine")]
pub(crate) struct Cli {
    /// The store folder.
    #[arg(long, global = true)]
    pub(crate) store: Option<PathBuf>,
    #[command(subcommand)]
    pub(crate) command: Command,
}

#[derive(Debug, Subcommand)]
pub(crate) enum Command {
    /// Put a file into the store.
    Store {
        #[arg(long)]
        input: PathBuf,
    },
    /// Read a blob's pages and write their text geometry and images.
    Analyze {
        #[arg(long)]
        sha256: Sha256Hex,
        #[arg(long)]
        recipe: u16,
        /// Which file to read.
        #[arg(long, value_enum, default_value_t = Source::Original)]
        source: Source,
    },
    /// Take an e-mail message apart.
    Mail {
        #[arg(long)]
        sha256: Sha256Hex,
    },
    /// Write the grid of a spreadsheet blob, for the viewer.
    Sheet {
        #[arg(long)]
        sha256: Sha256Hex,
        #[arg(long)]
        recipe: u16,
    },
    /// List a folder's files against a manifest.
    Scan {
        #[arg(long)]
        root: PathBuf,
        #[arg(long)]
        manifest: PathBuf,
        /// Look only at files with these extensions, as `pdf,txt`, in any case of letters; other
        /// files are neither read nor reported. Without it every file is looked at.
        #[arg(
            long,
            value_name = "EXT",
            value_delimiter = ',',
            value_parser = NonEmptyStringValueParser::new()
        )]
        include: Vec<String>,
    },
    /// Check a blob against its name.
    Verify {
        #[arg(long)]
        sha256: Sha256Hex,
    },
    /// Write the JSON Schema of every output.
    Schema {
        #[arg(long, default_value = "contracts/engine")]
        out: PathBuf,
    },
    /// The engine's version.
    Version,
}

/// The file `analyze` reads.
#[derive(Debug, Clone, Copy, PartialEq, Eq, ValueEnum)]
pub(crate) enum Source {
    /// The blob itself.
    Original,
    /// The view PDF made from it.
    View,
}
