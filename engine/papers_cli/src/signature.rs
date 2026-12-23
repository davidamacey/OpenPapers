//! The text signature of a document, for finding near copies: a 128-permutation `MinHash` over its
//! word 5-shingles (`docs/design/01_beyond_the_others.md` section B8). The sketch is minhash-rs:
//! <https://docs.rs/minhash-rs/0.6.0/minhash_rs/>.
//!
//! A word is a run of letters and digits, compared in lower case. A shingle goes into the sketch as
//! the first 64 bits of its SHA-256, so the slots do not depend on how Rust hashes a string.

use std::collections::VecDeque;

use minhash_rs::prelude::{MinHash, MinHasher};
use sha2::{Digest, Sha256};

const SHINGLE_WORDS: usize = 5;
const SLOTS: usize = 128;

/// The signature as it grows, page by page.
#[derive(Default)]
pub(crate) struct Signature {
    /// The last words, at most one shingle of them.
    window: VecDeque<String>,
    sketch: MinHash<u32, SLOTS>,
    /// A whole shingle is in the sketch.
    shingled: bool,
}

impl Signature {
    /// Adds text in reading order; shingles run on across calls.
    pub(crate) fn add(&mut self, text: &str) {
        let words = text.split(|c: char| !c.is_alphanumeric());
        for word in words.filter(|word| !word.is_empty()) {
            if self.window.len() == SHINGLE_WORDS {
                self.window.pop_front();
            }
            self.window.push_back(word.to_lowercase());
            if self.window.len() == SHINGLE_WORDS {
                self.insert();
                self.shingled = true;
            }
        }
    }

    /// The signature, or nothing for a document without a word. Fewer words than a shingle are one
    /// shingle.
    pub(crate) fn finish(mut self) -> Option<Vec<u32>> {
        if self.window.is_empty() {
            return None;
        }
        if !self.shingled {
            self.insert();
        }
        Some(self.sketch.into_words().to_vec())
    }

    fn insert(&mut self) {
        let mut hash = Sha256::new();
        for word in &self.window {
            hash.update(word);
            hash.update([0]);
        }
        let mut first = [0; 8];
        first.copy_from_slice(&hash.finalize()[..8]);
        self.sketch.insert(u64::from_le_bytes(first));
    }
}

#[cfg(test)]
mod tests {
    use super::Signature;

    fn of(parts: &[&str]) -> Option<Vec<u32>> {
        let mut signature = Signature::default();
        for part in parts {
            signature.add(part);
        }
        signature.finish()
    }

    fn words(range: std::ops::Range<u32>) -> String {
        let words: Vec<String> = range.map(|n| format!("word{n}")).collect();
        words.join(" ")
    }

    /// The share of equal slots: the estimate of the Jaccard similarity of the shingle sets.
    fn alike(a: &[u32], b: &[u32]) -> f64 {
        let equal = a.iter().zip(b).filter(|(x, y)| x == y).count();
        equal as f64 / a.len() as f64
    }

    #[test]
    fn a_document_without_a_word_has_none() {
        assert_eq!(of(&[]), None);
        assert_eq!(of(&["  ", "- . -"]), None);
    }

    #[test]
    fn it_has_128_slots_even_for_a_few_words() {
        assert_eq!(of(&["Paid in full"]).map(|s| s.len()), Some(128));
    }

    #[test]
    fn case_punctuation_and_line_breaks_do_not_change_it() {
        let one = of(&["The boiler was serviced, and the valve replaced."]);
        let other = of(&["THE BOILER WAS", "serviced and the valve", "replaced"]);

        assert!(one.is_some());
        assert_eq!(one, other);
    }

    #[test]
    fn a_near_copy_is_alike_and_another_text_is_not() {
        let original = of(&[&words(0..400)]).unwrap_or_default();
        let edited = of(&[&words(0..390), "changed at the end"]).unwrap_or_default();
        let other = of(&[&words(1000..1400)]).unwrap_or_default();

        assert!(
            alike(&original, &edited) > 0.85,
            "{}",
            alike(&original, &edited)
        );
        assert!(
            alike(&original, &other) < 0.1,
            "{}",
            alike(&original, &other)
        );
    }

    /// The signatures are stored and compared with later ones: a change of the hash, the crate or
    /// the shingles must not pass unseen.
    #[test]
    fn the_same_words_give_the_same_slots_in_every_release() {
        let slots = of(&["one two three four five six"]).unwrap_or_default();

        assert_eq!(
            slots.get(..4),
            Some(&[2_581_318_616, 1_442_877_498, 1_036_846_747, 2_458_409_558][..])
        );
    }
}
