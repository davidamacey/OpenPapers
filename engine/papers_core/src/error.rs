//! The engine's errors and the exit code of each (`docs/design/00_plan.md` section 11.2).

use std::io;

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// Why an input is refused (exit code 3): protected by a password; above the size or pixel limit;
/// more pages than the limit; a container that expands far beyond its size; a file that ends before
/// its format says it may; a file that cannot be parsed; an e-mail above the attachment limit;
/// messages attached inside messages deeper than the limit.
#[derive(
    Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema, thiserror::Error,
)]
#[serde(rename_all = "snake_case")]
#[expect(
    missing_docs,
    reason = "variant comments would turn the schema's string enum into a oneOf"
)]
pub enum RefusalCode {
    #[error("encrypted")]
    Encrypted,
    #[error("too_large")]
    TooLarge,
    #[error("too_many_pages")]
    TooManyPages,
    #[error("bomb")]
    Bomb,
    #[error("truncated")]
    Truncated,
    #[error("unreadable")]
    Unreadable,
    #[error("too_many_attachments")]
    TooManyAttachments,
    #[error("attachment_depth")]
    AttachmentDepth,
}

/// Which limit of one call was hit (exit code 4).
#[derive(
    Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema, thiserror::Error,
)]
#[serde(rename_all = "snake_case")]
#[expect(
    missing_docs,
    reason = "variant comments would turn the schema's string enum into a oneOf"
)]
pub enum LimitKind {
    #[error("time")]
    Time,
    #[error("memory")]
    Memory,
}

/// Everything that can go wrong in a command. Messages never carry file names or document text.
#[derive(Debug, thiserror::Error)]
pub enum EngineError {
    /// The input is refused.
    #[error("input refused: {0}")]
    Refused(#[from] RefusalCode),
    /// A limit was hit.
    #[error("limit hit: {0}")]
    Limit(#[from] LimitKind),
    /// The command was called wrongly.
    #[error("bad arguments: {0}")]
    BadArguments(String),
    /// An input or output operation failed.
    #[error("{context}: {source}")]
    Io {
        /// What was being done.
        context: &'static str,
        /// The failure.
        source: io::Error,
    },
    /// Anything else.
    #[error("{0}")]
    Internal(String),
}

/// The result of every engine operation.
pub type Result<T> = std::result::Result<T, EngineError>;

impl EngineError {
    /// The process exit code: 2 bad arguments, 3 refused, 4 limit, 5 internal.
    #[must_use]
    pub fn exit_code(&self) -> u8 {
        match self {
            Self::BadArguments(_) => 2,
            Self::Refused(_) => 3,
            Self::Limit(_) => 4,
            Self::Io { .. } | Self::Internal(_) => 5,
        }
    }

    /// A closure for `map_err` that records what was being done.
    pub fn io(context: &'static str) -> impl FnOnce(io::Error) -> Self {
        move |source| Self::Io { context, source }
    }

    /// An internal error that says what was being done when `error` happened.
    pub fn internal(context: &str, error: impl std::fmt::Display) -> Self {
        Self::Internal(format!("{context}: {error}"))
    }
}

#[cfg(test)]
mod tests {
    use super::{EngineError, LimitKind, RefusalCode};

    #[test]
    fn each_error_has_the_exit_code_of_the_contract() {
        let io = std::io::Error::other("x");

        assert_eq!(EngineError::BadArguments(String::new()).exit_code(), 2);
        assert_eq!(EngineError::from(RefusalCode::Bomb).exit_code(), 3);
        assert_eq!(EngineError::from(LimitKind::Time).exit_code(), 4);
        assert_eq!(EngineError::Internal(String::new()).exit_code(), 5);
        assert_eq!(EngineError::io("read")(io).exit_code(), 5);
    }

    #[test]
    fn a_refusal_code_prints_as_it_is_serialized() -> Result<(), serde_json::Error> {
        for code in [RefusalCode::TooManyPages, RefusalCode::Encrypted] {
            assert_eq!(serde_json::to_value(code)?, code.to_string());
        }
        Ok(())
    }
}
