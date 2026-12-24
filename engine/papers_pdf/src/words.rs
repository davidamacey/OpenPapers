//! Characters into words, and words into lines. `PDFium` gives characters only, in reading order.
//!
//! Text runs across the displayed page or, on a sideways page, down it, so every comparison is made
//! along the run of the text and across it.

use papers_core::contract::{Line, NormalBox, Word};

use crate::transform::Rect;

/// Two boxes share a line when they overlap, across the text, by this share of the smaller one.
const SAME_LINE: f32 = 0.5;
/// A gap this many line heights wide ends a word.
const WORD_GAP: f32 = 1.0;
/// A gap this many line heights wide ends a line, as between the columns of a page.
const LINE_GAP: f32 = 3.0;

/// The direction the text runs on the displayed page.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Axis {
    Horizontal,
    Vertical,
}

impl Axis {
    /// From the angle of a character on the unrotated page and the page's rotation, in degrees.
    pub(crate) fn of(angle: f32, rotation: u16) -> Self {
        let quarters = ((angle + f32::from(rotation)) / 90.0).round() as i32;
        if quarters.rem_euclid(2) == 0 {
            Self::Horizontal
        } else {
            Self::Vertical
        }
    }

    /// `(start, end)` along the text and across it.
    fn split(self, b: Rect) -> ((f32, f32), (f32, f32)) {
        match self {
            Self::Horizontal => ((b[0], b[2]), (b[1], b[3])),
            Self::Vertical => ((b[1], b[3]), (b[0], b[2])),
        }
    }
}

/// One character and its box on the displayed page, in points.
#[derive(Debug, Clone, Copy)]
pub(crate) struct Glyph {
    pub(crate) value: char,
    pub(crate) b: Rect,
    pub(crate) axis: Axis,
}

struct Run {
    t: String,
    b: Rect,
    axis: Axis,
}

impl Run {
    /// Whether a box set in `axis` continues this run, at most `gap` line heights further on.
    fn takes(&self, b: Rect, axis: Axis, gap: f32) -> bool {
        if axis != self.axis {
            return false;
        }
        let (along, across) = axis.split(self.b);
        let (next_along, next_across) = axis.split(b);
        let height = (across.1 - across.0).max(next_across.1 - next_across.0);
        let smaller = (across.1 - across.0).min(next_across.1 - next_across.0);
        let overlap = across.1.min(next_across.1) - across.0.max(next_across.0);
        let apart = (next_along.0 - along.1)
            .max(along.0 - next_along.1)
            .max(0.0);
        overlap > 0.0 && overlap >= SAME_LINE * smaller && apart <= gap * height
    }
}

fn union(a: Rect, b: Rect) -> Rect {
    [
        a[0].min(b[0]),
        a[1].min(b[1]),
        a[2].max(b[2]),
        a[3].max(b[3]),
    ]
}

fn words(glyphs: &[Glyph]) -> Vec<Run> {
    let mut found: Vec<Run> = Vec::new();
    let mut open = false;
    for glyph in glyphs {
        // PDFium marks a hyphen it took out at a line end with U+FFFE.
        let value = if glyph.value == '\u{fffe}' {
            '-'
        } else {
            glyph.value
        };
        if value.is_whitespace() || value.is_control() {
            open = false;
            continue;
        }
        match found.last_mut() {
            Some(word) if open && word.takes(glyph.b, glyph.axis, WORD_GAP) => {
                word.t.push(value);
                word.b = union(word.b, glyph.b);
            }
            _ => found.push(Run {
                t: value.to_string(),
                b: glyph.b,
                axis: glyph.axis,
            }),
        }
        open = true;
    }
    found
}

/// The lines of a page of `width` by `height` points, with boxes as fractions of the page.
/// Characters wholly outside the page are left out: nobody sees them.
pub(crate) fn lines(glyphs: &[Glyph], width: f32, height: f32) -> Vec<Line> {
    let visible: Vec<Glyph> = glyphs
        .iter()
        .filter(|g| g.b[2] > 0.0 && g.b[0] < width && g.b[3] > 0.0 && g.b[1] < height)
        .copied()
        .collect();
    let mut grouped: Vec<(Run, Vec<Run>)> = Vec::new();
    for word in words(&visible) {
        match grouped.last_mut() {
            Some((line, members)) if line.takes(word.b, word.axis, LINE_GAP) => {
                line.b = union(line.b, word.b);
                line.t.push(' ');
                line.t.push_str(&word.t);
                members.push(word);
            }
            _ => grouped.push((
                Run {
                    t: word.t.clone(),
                    b: word.b,
                    axis: word.axis,
                },
                vec![word],
            )),
        }
    }
    let normal = |b: Rect| -> NormalBox {
        [
            (b[0] / width).clamp(0.0, 1.0),
            (b[1] / height).clamp(0.0, 1.0),
            (b[2] / width).clamp(0.0, 1.0),
            (b[3] / height).clamp(0.0, 1.0),
        ]
    };
    grouped
        .into_iter()
        .map(|(line, members)| Line {
            t: line.t,
            b: normal(line.b),
            words: members
                .into_iter()
                .map(|word| Word {
                    t: word.t,
                    b: normal(word.b),
                })
                .collect(),
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::{Axis, Glyph, lines};

    /// A page of glyphs 5 points wide and 10 high, on a page of 100 by 200 points.
    fn across(text: &str, x: f32, y: f32) -> Vec<Glyph> {
        text.chars()
            .zip(0_u8..)
            .map(|(value, i)| {
                let left = x + 5.0 * f32::from(i);
                Glyph {
                    value,
                    b: [left, y, left + 5.0, y + 10.0],
                    axis: Axis::Horizontal,
                }
            })
            .collect()
    }

    fn close(a: [f32; 4], b: [f32; 4]) -> bool {
        a.iter().zip(b).all(|(a, b)| (a - b).abs() < 0.001)
    }

    fn texts(found: &[papers_core::contract::Line]) -> Vec<Vec<&str>> {
        found
            .iter()
            .map(|line| line.words.iter().map(|w| w.t.as_str()).collect())
            .collect()
    }

    #[test]
    fn known_boxes_give_known_words_and_lines() {
        let mut page = across("ab cd", 10.0, 20.0);
        page.extend(across("ef", 10.0, 40.0));

        let found = lines(&page, 100.0, 200.0);

        assert_eq!(texts(&found), [vec!["ab", "cd"], vec!["ef"]]);
        assert_eq!(found[0].t, "ab cd");
        assert!(close(found[0].b, [0.1, 0.1, 0.35, 0.15]));
        assert!(close(found[0].words[1].b, [0.25, 0.1, 0.35, 0.15]));
        assert!(close(found[1].b, [0.1, 0.2, 0.2, 0.25]));
    }

    #[test]
    fn columns_at_one_height_are_two_lines() {
        let mut page = across("ab", 0.0, 20.0);
        page.extend(across("cd", 60.0, 20.0));

        let found = lines(&page, 100.0, 200.0);

        assert_eq!(texts(&found), [vec!["ab"], vec!["cd"]]);
    }

    #[test]
    fn text_running_down_the_page_is_one_line() {
        let page: Vec<Glyph> = "ab c"
            .chars()
            .zip(0_u8..)
            .map(|(value, i)| {
                let top = 10.0 + 5.0 * f32::from(i);
                Glyph {
                    value,
                    b: [80.0, top, 90.0, top + 5.0],
                    axis: Axis::Vertical,
                }
            })
            .collect();

        let found = lines(&page, 100.0, 200.0);

        assert_eq!(texts(&found), [vec!["ab", "c"]]);
        assert!(close(found[0].b, [0.8, 0.05, 0.9, 0.15]));
    }

    #[test]
    fn a_character_off_the_page_is_left_out() {
        let found = lines(&across("ab", 120.0, 20.0), 100.0, 200.0);

        assert_eq!(found, Vec::new());
    }

    #[test]
    fn the_angle_of_a_character_and_the_page_rotation_give_the_axis() {
        assert_eq!(Axis::of(0.0, 0), Axis::Horizontal);
        assert_eq!(Axis::of(0.0, 90), Axis::Vertical);
        assert_eq!(Axis::of(270.0, 90), Axis::Horizontal);
        assert_eq!(Axis::of(359.0, 180), Axis::Horizontal);
    }
}
