//! Telling a web page that starts with blank lines from plain text. `file-format` matches HTML only
//! at the first byte, and saved pages often begin with empty lines or tabs (`GovDocs1` has several).

/// How a web page begins once its leading whitespace is skipped, compared without case.
const OPENINGS: [&[u8]; 4] = [b"<!doctype html", b"<html", b"<head", b"<body"];
/// The byte order mark a UTF-8 file may start with.
const BOM: &[u8] = b"\xEF\xBB\xBF";

/// Whether `head`, past a byte order mark and whitespace, opens like a web page.
pub(crate) fn looks_like_html(head: &[u8]) -> bool {
    let body = head.strip_prefix(BOM).unwrap_or(head);
    let start = body
        .iter()
        .position(|byte| !byte.is_ascii_whitespace())
        .unwrap_or(body.len());
    let rest = &body[start..];
    OPENINGS.iter().any(|opening| {
        rest.len() >= opening.len() && rest[..opening.len()].eq_ignore_ascii_case(opening)
    })
}

#[cfg(test)]
mod tests {
    use super::looks_like_html;

    #[test]
    fn a_page_after_blank_lines_is_html_and_text_that_mentions_tags_is_not() {
        let blank_lines = b"\r\n\r\n\t\t<!DOCTYPE html PUBLIC \"-//W3C//DTD XHTML 1.0\">";
        let head_first = b"<HEAD><link rel=\"stylesheet\">";
        let with_bom = b"\xEF\xBB\xBF  <html lang=\"en\">";
        let notes = b"Remember to fix the <html> tag on the site.";
        let markdown = b"# Title\n\n<details>open</details>";

        assert!(looks_like_html(blank_lines));
        assert!(looks_like_html(head_first));
        assert!(looks_like_html(with_bom));
        assert!(!looks_like_html(notes));
        assert!(!looks_like_html(markdown));
        assert!(!looks_like_html(b"   "));
    }
}
