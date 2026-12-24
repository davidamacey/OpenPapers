//! The bounds of one engine call (`docs/design/00_plan.md` section 10.2). The environment variables
//! are the worker's own settings, so a value set for the worker reaches the engine it starts.

use std::time::Duration;

use crate::error::{EngineError, Result};

const MIB: u64 = 1024 * 1024;

/// The bounds of one call.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Limits {
    /// Most pages of a document.
    pub max_pages: u32,
    /// Most bytes of an input.
    pub max_input_bytes: u64,
    /// Longest a call that parses an untrusted file may run.
    pub timeout: Duration,
    /// Most address space such a call may use.
    pub memory_bytes: u64,
}

impl Default for Limits {
    fn default() -> Self {
        Self {
            max_pages: 3000,
            max_input_bytes: 512 * MIB,
            timeout: Duration::from_secs(300),
            memory_bytes: 2048 * MIB,
        }
    }
}

impl Limits {
    /// The defaults, overridden by the environment of this process.
    ///
    /// # Errors
    ///
    /// Bad arguments when a set variable is not a whole number above zero.
    pub fn from_env() -> Result<Self> {
        Self::from_vars(|name| std::env::var(name).ok())
    }

    /// The defaults, overridden by what `get` answers. An empty answer counts as unset.
    ///
    /// # Errors
    ///
    /// Bad arguments when a value is not a whole number above zero.
    pub fn from_vars(get: impl Fn(&str) -> Option<String>) -> Result<Self> {
        let number = |name: &str| -> Result<Option<u64>> {
            let Some(text) = get(name).filter(|t| !t.is_empty()) else {
                return Ok(None);
            };
            match text.parse::<u64>() {
                Ok(value) if value > 0 => Ok(Some(value)),
                _ => Err(EngineError::BadArguments(format!(
                    "{name} must be a whole number above zero"
                ))),
            }
        };
        let mut limits = Self::default();
        if let Some(pages) = number("OPENPAPERS_MAX_PAGES")? {
            limits.max_pages = u32::try_from(pages).unwrap_or(u32::MAX);
        }
        if let Some(mib) = number("OPENPAPERS_MAX_UPLOAD_MB")? {
            limits.max_input_bytes = mib.saturating_mul(MIB);
        }
        if let Some(seconds) = number("OPENPAPERS_ENGINE_TIMEOUT_S")? {
            limits.timeout = Duration::from_secs(seconds);
        }
        if let Some(mib) = number("OPENPAPERS_ENGINE_MEMORY_MB")? {
            limits.memory_bytes = mib.saturating_mul(MIB);
        }
        Ok(limits)
    }
}

#[cfg(test)]
mod tests {
    use super::Limits;

    #[test]
    fn a_set_variable_overrides_and_an_empty_one_does_not() {
        let limits = Limits::from_vars(|name| match name {
            "OPENPAPERS_MAX_PAGES" => Some("5".to_owned()),
            "OPENPAPERS_MAX_UPLOAD_MB" => Some(String::new()),
            _ => None,
        });

        let limits = limits.ok();

        assert_eq!(limits.map(|l| l.max_pages), Some(5));
        assert_eq!(
            limits.map(|l| l.max_input_bytes),
            Some(Limits::default().max_input_bytes)
        );
    }

    #[test]
    fn a_value_that_is_no_positive_number_is_a_bad_argument() {
        for bad in ["0", "-1", "ten"] {
            let answer = Limits::from_vars(|_| Some(bad.to_owned()));

            assert_eq!(answer.err().map(|e| e.exit_code()), Some(2), "{bad}");
        }
    }
}
