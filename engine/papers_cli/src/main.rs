//! `papers-engine`: one command per run, one JSON document on stdout (NDJSON for `scan`), logs on
//! stderr. The commands and exit codes are in `docs/design/00_plan.md` section 11.2.
//!
//! A run that the memory limit stops dies by a signal; a caller counts that as exit code 4.

#![forbid(unsafe_code)]

mod analyze;
mod args;
mod bounds;
mod commands;
mod output;
mod signature;

use std::panic::{AssertUnwindSafe, catch_unwind};
use std::process::ExitCode;

use clap::Parser;

/// The exit code of a command that panicked.
const INTERNAL: u8 = 5;

fn main() -> ExitCode {
    let cli = match args::Cli::try_parse() {
        Ok(cli) => cli,
        Err(error) => {
            // Help goes to stdout and succeeds; a wrong call goes to stderr with code 2.
            let code = if error.use_stderr() { 2 } else { 0 };
            if error.print().is_err() {
                return ExitCode::from(INTERNAL);
            }
            return ExitCode::from(code);
        }
    };
    match catch_unwind(AssertUnwindSafe(|| commands::run(cli))) {
        Ok(Ok(())) => ExitCode::SUCCESS,
        Ok(Err(error)) => output::failure(&error),
        Err(_) => {
            eprintln!("papers-engine: the command panicked");
            ExitCode::from(INTERNAL)
        }
    }
}
