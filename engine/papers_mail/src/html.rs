//! The HTML body: pictures shown by `cid:` become data URLs, and plain text becomes a page.

use std::collections::HashSet;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;

use crate::{Inline, Part};

/// Most picture bytes written into a body; a picture above it stays an attachment.
const MAX_INLINE: usize = 10 * 1024 * 1024;

/// Writes the pictures `html` refers to into it, and drops them from the attachments.
pub(crate) fn inline_pictures(
    html: Option<String>,
    pictures: &[Inline],
    mut files: Vec<Part>,
) -> (Option<String>, Vec<Part>) {
    let Some(mut html) = html else {
        return (None, files);
    };
    let mut longest_first: Vec<&Inline> = pictures.iter().collect();
    // So that `cid:ab` is replaced before `cid:a`.
    longest_first.sort_by_key(|picture| std::cmp::Reverse(picture.cid.len()));
    let mut written = HashSet::new();
    let mut room = MAX_INLINE;
    for picture in longest_first {
        let reference = format!("cid:{}", picture.cid);
        if picture.bytes.len() > room || !html.contains(&reference) || !is_media_type(&picture.mime)
        {
            continue;
        }
        room -= picture.bytes.len();
        let url = format!(
            "data:{};base64,{}",
            picture.mime,
            STANDARD.encode(&picture.bytes)
        );
        html = html.replace(&reference, &url);
        written.insert(picture.cid.as_str());
    }
    files.retain(|file| file.cid.as_deref().is_none_or(|cid| !written.contains(cid)));
    (Some(html), files)
}

/// Only plain type characters may go into the URL.
fn is_media_type(mime: &str) -> bool {
    mime.starts_with("image/")
        && mime
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"/+.-".contains(&b))
}

/// A page showing `text` as it is.
pub(crate) fn text_page(text: &str) -> String {
    let mut page = String::from("<pre style=\"white-space: pre-wrap\">");
    for c in text.chars() {
        match c {
            '&' => page.push_str("&amp;"),
            '<' => page.push_str("&lt;"),
            '>' => page.push_str("&gt;"),
            _ => page.push(c),
        }
    }
    page.push_str("</pre>");
    page
}

#[cfg(test)]
mod tests {
    use super::{inline_pictures, text_page};
    use crate::{Inline, Part};

    fn picture(cid: &str, mime: &str) -> Inline {
        Inline {
            cid: cid.to_owned(),
            mime: mime.to_owned(),
            bytes: b"abc".to_vec(),
        }
    }

    fn file(cid: Option<&str>) -> Part {
        Part {
            name: None,
            bytes: Vec::new(),
            cid: cid.map(str::to_owned),
            is_message: false,
        }
    }

    #[test]
    fn a_referenced_picture_goes_into_the_body_and_out_of_the_attachments() {
        let pictures = [picture("a", "image/png"), picture("ab", "image/gif")];
        let body = Some("<img src=\"cid:a\"><img src=\"cid:ab\">".to_owned());

        let (body, files) = inline_pictures(body, &pictures, vec![file(Some("a")), file(None)]);

        assert_eq!(
            body.as_deref(),
            Some(
                "<img src=\"data:image/png;base64,YWJj\"><img src=\"data:image/gif;base64,YWJj\">"
            )
        );
        assert_eq!(files.len(), 1);
    }

    #[test]
    fn an_unreferenced_or_odd_picture_stays_an_attachment() {
        let pictures = [
            picture("a", "image/png"),
            picture("b", "image/png\"><script>"),
        ];
        let body = Some("<img src=\"cid:b\">".to_owned());

        let (body, files) =
            inline_pictures(body, &pictures, vec![file(Some("a")), file(Some("b"))]);

        assert_eq!(body.as_deref(), Some("<img src=\"cid:b\">"));
        assert_eq!(files.len(), 2);
    }

    #[test]
    fn plain_text_is_escaped() {
        assert!(text_page("a < b & c").contains("a &lt; b &amp; c"));
    }
}
