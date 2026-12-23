//! Grouping glyph boxes into words.

use serde::Serialize;

/// One character and its box as `[x0, y0, x1, y1]`.
pub struct Glyph {
    /// The character.
    pub value: char,
    /// Left, bottom, right, top in points.
    pub bounds: [f32; 4],
}

/// A run of glyphs without white space or a line break, with the box around them.
#[derive(Debug, PartialEq, Serialize)]
pub struct Word {
    /// The word's text.
    pub t: String,
    /// Left, bottom, right, top in points.
    pub b: [f32; 4],
}

/// Whether two boxes share a line: their vertical ranges overlap.
fn same_line(a: &[f32; 4], b: &[f32; 4]) -> bool {
    a[1] < b[3] && b[1] < a[3]
}

/// Words in reading order as PDFium gives the glyphs.
pub fn group(glyphs: &[Glyph]) -> Vec<Word> {
    let mut words: Vec<Word> = Vec::new();
    let mut open = false;
    for glyph in glyphs {
        if glyph.value.is_whitespace() || glyph.value.is_control() {
            open = false;
            continue;
        }
        match words.last_mut() {
            Some(word) if open && same_line(&word.b, &glyph.bounds) => {
                word.t.push(glyph.value);
                word.b = [
                    word.b[0].min(glyph.bounds[0]),
                    word.b[1].min(glyph.bounds[1]),
                    word.b[2].max(glyph.bounds[2]),
                    word.b[3].max(glyph.bounds[3]),
                ];
            }
            _ => words.push(Word {
                t: glyph.value.to_string(),
                b: glyph.bounds,
            }),
        }
        open = true;
    }
    words
}

#[cfg(test)]
mod tests {
    use super::{Glyph, Word, group};

    fn glyph(value: char, x: f32, y: f32) -> Glyph {
        Glyph {
            value,
            bounds: [x, y, x + 5.0, y + 10.0],
        }
    }

    #[test]
    fn white_space_and_a_new_line_end_a_word() {
        let glyphs = [
            glyph('a', 0.0, 100.0),
            glyph('b', 5.0, 100.0),
            glyph(' ', 10.0, 100.0),
            glyph('c', 15.0, 100.0),
            glyph('d', 0.0, 80.0),
        ];

        let words = group(&glyphs);

        assert_eq!(
            words,
            [
                Word {
                    t: "ab".to_owned(),
                    b: [0.0, 100.0, 10.0, 110.0]
                },
                Word {
                    t: "c".to_owned(),
                    b: [15.0, 100.0, 20.0, 110.0]
                },
                Word {
                    t: "d".to_owned(),
                    b: [0.0, 80.0, 5.0, 90.0]
                },
            ]
        );
    }
}
