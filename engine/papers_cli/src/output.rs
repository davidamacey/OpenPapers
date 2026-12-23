//! What goes to stdout: one JSON document per line.

use std::io::{self, Write};
use std::process::ExitCode;

use papers_core::contract::{LimitHit, Refusal};
use papers_core::{EngineError, Result};
use serde::Serialize;

/// Writes `value` as one line.
///
/// # Errors
///
/// An I/O or encoding error.
pub(crate) fn line(out: &mut impl Write, value: &impl Serialize) -> Result<()> {
    serde_json::to_writer(&mut *out, value)
        .map_err(|error| EngineError::internal("write the answer", error))?;
    out.write_all(b"\n")
        .map_err(EngineError::io("write the answer"))
}

/// Writes `value` as the whole answer.
///
/// # Errors
///
/// An I/O or encoding error.
pub(crate) fn answer(value: &impl Serialize) -> Result<()> {
    let mut out = io::stdout().lock();
    line(&mut out, value)?;
    out.flush().map_err(EngineError::io("write the answer"))
}

/// Says why a command failed: a refusal or a limit as JSON on stdout, everything on stderr. Gives
/// the exit code.
pub(crate) fn report(error: &EngineError) -> u8 {
    let said = match error {
        EngineError::Refused(refused) => answer(&Refusal { refused: *refused }),
        EngineError::Limit(limit) => answer(&LimitHit { limit: *limit }),
        _ => Ok(()),
    };
    eprintln!("papers-engine: {error}");
    match said {
        Ok(()) => error.exit_code(),
        Err(failed) => {
            eprintln!("papers-engine: {failed}");
            failed.exit_code()
        }
    }
}

/// [`report`] as the process's exit code.
pub(crate) fn failure(error: &EngineError) -> ExitCode {
    ExitCode::from(report(error))
}
