//! The time and address-space limits of a run that parses an untrusted file.

use std::thread;

use papers_core::{EngineError, LimitKind, Limits, Result};
use rustix::process::{Resource, Rlimit, getrlimit, setrlimit};

use crate::output;

/// Lowers the address-space limit and starts the clock. A limit the caller already set lower stays.
///
/// # Errors
///
/// An internal error when the limit cannot be set.
pub(crate) fn apply(limits: &Limits) -> Result<()> {
    let old = getrlimit(Resource::As);
    let current = [old.current, old.maximum, Some(limits.memory_bytes)]
        .into_iter()
        .flatten()
        .min();
    setrlimit(
        Resource::As,
        Rlimit {
            current,
            maximum: old.maximum,
        },
    )
    .map_err(|error| EngineError::internal("set the memory limit", error))?;
    let timeout = limits.timeout;
    thread::spawn(move || {
        thread::sleep(timeout);
        let hit = EngineError::from(LimitKind::Time);
        // Half-written files are temporary ones, so ending here leaves nothing under a real name.
        let code = output::report(&hit);
        std::process::exit(i32::from(code));
    });
    Ok(())
}
