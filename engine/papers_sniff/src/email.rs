//! Telling an RFC 5322 message from other text. `mail-parser` reads any bytes as a message, so it
//! cannot answer this.

/// Header fields that start a message.
const ORIGIN: [&str; 4] = ["from", "received", "return-path", "delivered-to"];
/// Header fields that confirm it.
const COMPANION: [&str; 6] = [
    "to",
    "subject",
    "date",
    "message-id",
    "mime-version",
    "content-type",
];

/// Whether `head` begins with a header block of a message: only fields and their continuation lines
/// up to the first empty line, with an origin field and another mail field among them.
pub(crate) fn looks_like_email(head: &[u8]) -> bool {
    let text = String::from_utf8_lossy(head);
    let (mut origin, mut companion, mut first) = (false, false, true);
    for line in text.lines() {
        if line.is_empty() {
            break;
        }
        if line.starts_with([' ', '\t']) && !first {
            continue;
        }
        // mbox files put this envelope line before the headers.
        if first && line.starts_with("From ") {
            continue;
        }
        first = false;
        let Some((name, _)) = line.split_once(':') else {
            return false;
        };
        if name.is_empty() || !name.bytes().all(|b| b.is_ascii_graphic()) {
            return false;
        }
        let name = name.to_ascii_lowercase();
        origin |= ORIGIN.contains(&name.as_str());
        companion |= COMPANION.contains(&name.as_str());
    }
    origin && companion
}

#[cfg(test)]
mod tests {
    use super::looks_like_email;

    #[test]
    fn a_header_block_is_an_email_and_prose_is_not() {
        let mail = b"Received: by x\r\n\tfor y\r\nFrom: a@example.org\r\nSubject: s\r\n\r\nbody";
        let notes = b"Shopping:\nfrom the shop\n";
        let yaml = b"name: x\nto: y\n";
        let memo = b"From: me\n\nSee you.";

        assert!(looks_like_email(mail));
        assert!(!looks_like_email(notes));
        assert!(!looks_like_email(yaml));
        assert!(!looks_like_email(memo));
    }
}
