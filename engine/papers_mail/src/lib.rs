//! Unpacking e-mail messages within bounded depth and size.
//!
//! `.eml` is read by `mail-parser`, Outlook `.msg` by `msg_parser`. The direct attachments become
//! blobs; an attached message stays one attachment and is unpacked when it is processed itself, but
//! the whole tree is held to the depth and count limits first. Pictures the HTML body shows by
//! `cid:` are written into it as data URLs.

#![forbid(unsafe_code)]

mod eml;
mod html;
mod msg;

use std::fs;
use std::io::Write;

use papers_core::contract::{Attachment, MailHeaders, MailOutput};
use papers_core::{EngineError, RefusalCode, Result, Sha256Hex};
use papers_sniff::Format;
use papers_store::{AtomicFile, Store};

/// Most attachments of a message, counted through the attached messages.
pub const MAX_ATTACHMENTS: usize = 200;
/// Deepest nesting of messages inside messages.
pub const MAX_DEPTH: usize = 3;

/// One attached file as read from the message.
#[derive(Debug)]
struct Part {
    name: Option<String>,
    bytes: Vec<u8>,
    cid: Option<String>,
    is_message: bool,
}

/// A picture the body may refer to.
#[derive(Debug)]
struct Inline {
    cid: String,
    mime: String,
    bytes: Vec<u8>,
}

/// A message taken apart, before anything is written.
#[derive(Debug, Default)]
struct Parsed {
    headers: MailHeaders,
    html: Option<String>,
    inline: Vec<Inline>,
    files: Vec<Part>,
}

/// Counts attachments through the tree of messages.
#[derive(Default)]
struct Count(usize);

impl Count {
    /// Adds one attachment.
    fn add(&mut self) -> Result<()> {
        self.0 += 1;
        if self.0 > MAX_ATTACHMENTS {
            return Err(RefusalCode::TooManyAttachments.into());
        }
        Ok(())
    }

    /// Whether a message may be opened `depth` messages deep.
    fn enter(depth: usize) -> Result<()> {
        if depth > MAX_DEPTH {
            return Err(RefusalCode::AttachmentDepth.into());
        }
        Ok(())
    }
}

/// Takes the message in the blob `sha` apart: stores its attachments as blobs and writes its HTML
/// body to `derived/<sha>/mail/body.html`.
///
/// # Errors
///
/// Bad arguments when the blob is missing or no message, a refusal above the limits, or an I/O
/// error.
pub fn unpack(store: &Store, sha: &Sha256Hex, max_bytes: u64) -> Result<MailOutput> {
    let path = store.blob_path(sha);
    let size = fs::metadata(&path)
        .map_err(|_| EngineError::BadArguments("no blob with this sha256".to_owned()))?
        .len();
    if size > max_bytes {
        return Err(RefusalCode::TooLarge.into());
    }
    let parsed = match papers_sniff::sniff(&path)?.format {
        Format::Msg => msg::read(&path)?,
        // A message with few header lines looks like text; the caller says it is mail.
        Format::Eml | Format::Text => {
            eml::read(&fs::read(&path).map_err(EngineError::io("read the message"))?)?
        }
        _ => {
            return Err(EngineError::BadArguments(
                "the blob is not an e-mail message".to_owned(),
            ));
        }
    };
    let (body, files) = html::inline_pictures(parsed.html, &parsed.inline, parsed.files);
    let body_html_path = match body {
        Some(body) => Some(write_body(store, sha, &body)?),
        None => None,
    };
    let attachments = files
        .into_iter()
        .zip(1..)
        .map(|(part, number)| keep(store, &part, number, max_bytes))
        .collect::<Result<Vec<_>>>()?;
    Ok(MailOutput {
        headers: parsed.headers,
        body_html_path,
        attachments,
    })
}

fn write_body(store: &Store, sha: &Sha256Hex, body: &str) -> Result<String> {
    let path = store.derived_base(sha).join("mail/body.html");
    let mut file = AtomicFile::create(&path)?;
    // The body is UTF-8 now, whatever a charset line inside it says; the first one counts.
    file.write_all(b"<meta charset=\"utf-8\">\n")
        .and_then(|()| file.write_all(body.as_bytes()))
        .map_err(EngineError::io("write the body"))?;
    file.commit()?;
    Ok(store.relative(&path))
}

fn keep(store: &Store, part: &Part, number: usize, max_bytes: u64) -> Result<Attachment> {
    let placed = store
        .stage(part.bytes.as_slice(), max_bytes)?
        .place(store)?;
    let mime = if part.is_message {
        "message/rfc822".to_owned()
    } else {
        papers_sniff::sniff(&placed.path).map_or_else(
            // A part that claims to be a container and is none is still a file to keep.
            |_| "application/octet-stream".to_owned(),
            |found| found.mime,
        )
    };
    Ok(Attachment {
        sha256: placed.sha256.to_string(),
        filename: file_name(part.name.as_deref(), number),
        mime,
    })
}

/// The name a message gives a file, without folders or control characters.
fn file_name(name: Option<&str>, number: usize) -> String {
    let last = name
        .and_then(|name| name.rsplit(['/', '\\']).next())
        .unwrap_or_default();
    let clean: String = last.chars().filter(|c| !c.is_control()).take(200).collect();
    let clean = clean.trim();
    if clean.is_empty() || clean == "." || clean == ".." {
        format!("attachment-{number}")
    } else {
        clean.to_owned()
    }
}

/// `Name <address>`, or whichever of the two there is.
fn mailbox(name: Option<&str>, address: Option<&str>) -> Option<String> {
    let name = name.filter(|n| !n.is_empty());
    let address = address.filter(|a| !a.is_empty());
    match (name, address) {
        (Some(name), Some(address)) if name != address => Some(format!("{name} <{address}>")),
        (_, Some(address)) => Some(address.to_owned()),
        (name, None) => name.map(str::to_owned),
    }
}

#[cfg(test)]
mod tests {
    use super::{Count, MAX_ATTACHMENTS, MAX_DEPTH, file_name, mailbox};

    #[test]
    fn a_name_keeps_no_folder_and_is_never_empty() {
        assert_eq!(file_name(Some("../../etc/passwd"), 1), "passwd");
        assert_eq!(file_name(Some("C:\\x\\a.pdf"), 1), "a.pdf");
        assert_eq!(file_name(Some("a\u{0}b\n.txt"), 1), "ab.txt");
        assert_eq!(file_name(Some(".."), 2), "attachment-2");
        assert_eq!(file_name(None, 3), "attachment-3");
    }

    #[test]
    fn a_mailbox_shows_what_it_has() {
        assert_eq!(
            mailbox(Some("A"), Some("a@example.org")).as_deref(),
            Some("A <a@example.org>")
        );
        assert_eq!(
            mailbox(Some(""), Some("a@example.org")).as_deref(),
            Some("a@example.org")
        );
        assert_eq!(mailbox(None, None), None);
    }

    #[test]
    fn the_count_and_depth_limits_refuse() {
        let mut count = Count::default();
        for _ in 0..MAX_ATTACHMENTS {
            assert!(count.add().is_ok());
        }

        assert!(count.add().is_err());
        assert!(Count::enter(MAX_DEPTH).is_ok());
        assert!(Count::enter(MAX_DEPTH + 1).is_err());
    }
}
