//! Shared types, typed errors and the schemas of the engine's JSON output.

#![forbid(unsafe_code)]

pub mod contract;
mod error;
mod hash;
mod limits;

pub use error::{EngineError, LimitKind, RefusalCode, Result};
pub use hash::Sha256Hex;
pub use limits::Limits;
