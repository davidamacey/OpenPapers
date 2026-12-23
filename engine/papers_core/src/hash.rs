//! A SHA-256 as the lower-case hex text the store and the database use.

use std::fmt;
use std::str::FromStr;

use crate::error::EngineError;

/// Sixty-four lower-case hex digits.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct Sha256Hex(String);

impl Sha256Hex {
    /// The hex text of a digest.
    #[must_use]
    pub fn from_digest(digest: &[u8]) -> Self {
        Self(hex::encode(digest))
    }

    /// The text.
    #[must_use]
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl FromStr for Sha256Hex {
    type Err = EngineError;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        let lower_hex = |b: u8| b.is_ascii_digit() || (b'a'..=b'f').contains(&b);
        if text.len() == 64 && text.bytes().all(lower_hex) {
            Ok(Self(text.to_owned()))
        } else {
            Err(EngineError::BadArguments(
                "a sha256 is 64 lower-case hex digits".to_owned(),
            ))
        }
    }
}

impl fmt::Display for Sha256Hex {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

#[cfg(test)]
mod tests {
    use super::Sha256Hex;

    #[test]
    fn only_64_lower_case_hex_digits_are_a_hash() {
        let good = "ab".repeat(32);

        assert_eq!(
            good.parse::<Sha256Hex>().map(|h| h.to_string()).ok(),
            Some(good.clone())
        );
        for bad in [
            "",
            "ab",
            &good.to_uppercase(),
            &"g".repeat(64),
            "../etc/passwd",
        ] {
            assert!(bad.parse::<Sha256Hex>().is_err(), "{bad}");
        }
    }
}
