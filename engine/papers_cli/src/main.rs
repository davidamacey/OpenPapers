//! `papers-engine`: one command per run, one JSON document on stdout, logs on stderr.
//! The commands and exit codes are in `docs/design/00_plan.md` section 11.2.

#![forbid(unsafe_code)]

use std::process::ExitCode;

/// Exit code for bad arguments (the CLI contract).
const BAD_ARGUMENTS: u8 = 2;

fn main() -> ExitCode {
    eprintln!("papers-engine: no command is built yet");
    ExitCode::from(BAD_ARGUMENTS)
}
