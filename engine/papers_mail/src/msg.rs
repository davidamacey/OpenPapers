//! Outlook `.msg` messages, read by `msg_parser`.
//!
//! An attached Outlook message that has no bytes of its own cannot be written out as a file; it is
//! counted against the limits and left out, and the count is logged.

use std::path::Path;

use mail_parser::MessageParser;
use msg_parser::Outlook;
use papers_core::contract::MailHeaders;
use papers_core::{RefusalCode, Result};

use crate::html::text_page;
use crate::{Count, Inline, Parsed, Part, mailbox};

pub(crate) fn read(path: &Path) -> Result<Parsed> {
    let outlook = Outlook::from_path(path).map_err(|_| RefusalCode::Unreadable)?;
    walk(&outlook, 0, &mut Count::default())?;
    let mut parsed = Parsed {
        headers: headers(&outlook),
        html: body(&outlook),
        ..Parsed::default()
    };
    let mut left_out = 0_usize;
    for attached in &outlook.attachments {
        if attached.payload_bytes.is_empty() && attached.is_embedded_message() {
            left_out += 1;
            continue;
        }
        let cid = Some(attached.content_id.clone()).filter(|cid| !cid.is_empty());
        if let Some(cid) = &cid {
            parsed.inline.push(Inline {
                cid: cid.clone(),
                mime: attached.mime_tag.to_ascii_lowercase(),
                bytes: attached.payload_bytes.clone(),
            });
        }
        let name = [
            &attached.long_file_name,
            &attached.file_name,
            &attached.display_name,
        ]
        .into_iter()
        .find(|name| !name.is_empty())
        .cloned();
        parsed.files.push(Part {
            name,
            bytes: attached.payload_bytes.clone(),
            cid,
            is_message: false,
        });
    }
    if left_out > 0 {
        eprintln!("papers-engine: {left_out} attached Outlook messages were not extracted");
    }
    Ok(parsed)
}

fn walk(message: &Outlook, depth: usize, count: &mut Count) -> Result<()> {
    Count::enter(depth)?;
    for attached in &message.attachments {
        count.add()?;
        if attached.is_embedded_message()
            && let Some(Ok(inner)) = attached.as_message()
        {
            walk(&inner, depth + 1, count)?;
        }
    }
    Ok(())
}

fn headers(message: &Outlook) -> MailHeaders {
    let person = |p: &msg_parser::Person| mailbox(Some(&p.name), Some(&p.email));
    let text = |s: &str| Some(s.to_owned()).filter(|s| !s.is_empty());
    MailHeaders {
        from: person(&message.sender),
        to: message.to.iter().filter_map(person).collect(),
        cc: message.cc.iter().filter_map(person).collect(),
        subject: text(&message.subject),
        date: rfc3339(&message.headers.date).or_else(|| text(&message.client_submit_time)),
        message_id: text(message.headers.message_id.trim_matches(['<', '>'])),
    }
}

/// The `Date` header of the transport headers, which `msg_parser` gives as it was written.
fn rfc3339(date: &str) -> Option<String> {
    if date.is_empty() {
        return None;
    }
    let header = format!("Date: {date}\r\n\r\n");
    MessageParser::new()
        .parse(header.as_str())
        .and_then(|message| message.date())
        .map(|date| date.to_rfc3339())
}

fn body(message: &Outlook) -> Option<String> {
    if !message.html.is_empty() {
        return Some(message.html.clone());
    }
    (!message.body.is_empty()).then(|| text_page(&message.body))
}
