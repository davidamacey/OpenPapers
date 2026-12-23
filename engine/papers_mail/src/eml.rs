//! RFC 5322 messages, read by `mail-parser`.

use std::borrow::Cow;

use mail_parser::{AddressList, MessageParser, MessagePart, MessageRef};
use papers_core::contract::MailHeaders;
use papers_core::{RefusalCode, Result};

use crate::{Count, Inline, Parsed, Part, mailbox};

pub(crate) fn read(raw: &[u8]) -> Result<Parsed> {
    let message = MessageParser::new()
        .parse(raw)
        .ok_or(RefusalCode::Unreadable)?;
    let root = message.root();
    walk(root, 0, &mut Count::default())?;
    Ok(Parsed {
        headers: headers(root),
        html: root.body_html(0).map(Cow::into_owned),
        inline: root.parts().filter_map(picture).collect(),
        files: root
            .attachments()
            .filter(|part| !part.is_multipart())
            .map(file)
            .collect(),
    })
}

/// Holds the whole tree of attached messages to the limits.
fn walk(message: MessageRef<'_>, depth: usize, count: &mut Count) -> Result<()> {
    Count::enter(depth)?;
    for part in message.attachments() {
        count.add()?;
        if let Some(attached) = part.nested() {
            walk(attached, depth + 1, count)?;
        }
    }
    Ok(())
}

fn headers(message: MessageRef<'_>) -> MailHeaders {
    MailHeaders {
        from: addresses(message.from()).into_iter().next(),
        to: addresses(message.to()),
        cc: addresses(message.cc()),
        subject: message.subject().map(str::to_owned),
        date: message.date().map(|date| date.to_rfc3339()),
        message_id: message.message_id().map(str::to_owned),
    }
}

fn addresses(list: Option<AddressList<'_>>) -> Vec<String> {
    list.map_or_else(Vec::new, |list| {
        list.mailboxes()
            .filter_map(|one| mailbox(one.name(), one.address()))
            .collect()
    })
}

fn media_type(part: MessagePart<'_>) -> Option<String> {
    let declared = part.content_type()?;
    Some(format!("{}/{}", declared.ctype(), declared.subtype()?))
}

fn picture(part: MessagePart<'_>) -> Option<Inline> {
    let cid = part.content_id()?;
    let mime = media_type(part)?;
    mime.starts_with("image/").then(|| Inline {
        cid: cid.to_owned(),
        mime,
        bytes: part.decoded().into_owned(),
    })
}

fn file(part: MessagePart<'_>) -> Part {
    let attached = part.nested();
    let bytes = match attached {
        Some(message) => message.raw().to_vec(),
        None => part.decoded().into_owned(),
    };
    let name = part.attachment_name().map(str::to_owned).or_else(|| {
        let subject = attached?.subject()?;
        Some(format!("{subject}.eml"))
    });
    Part {
        name,
        bytes,
        cid: part.content_id().map(str::to_owned),
        is_message: attached.is_some(),
    }
}
