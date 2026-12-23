//! Messages taken apart into a temporary store.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fs;
    use std::path::PathBuf;

    use papers_core::contract::MailOutput;
    use papers_core::{EngineError, RefusalCode, Sha256Hex};
    use papers_mail::unpack;
    use papers_store::Store;

    const LIMIT: u64 = 10 * 1024 * 1024;

    fn put(store: &Store, bytes: &[u8]) -> Result<Sha256Hex, EngineError> {
        Ok(store.stage(bytes, LIMIT)?.place(store)?.sha256)
    }

    fn unpacked(bytes: &[u8]) -> Result<(tempfile::TempDir, MailOutput), Box<dyn Error>> {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());
        let sha = put(&store, bytes)?;
        let output = unpack(&store, &sha, LIMIT)?;
        Ok((dir, output))
    }

    /// `depth` messages inside one another.
    fn nested(depth: usize) -> String {
        let mut message = "From: a@example.org\r\nTo: b@example.org\r\n\r\ninner\r\n".to_owned();
        for level in 0..depth {
            message = format!(
                "From: a@example.org\r\nTo: b@example.org\r\n\
                 Content-Type: multipart/mixed; boundary=b{level}\r\n\r\n\
                 --b{level}\r\nContent-Type: text/plain\r\n\r\nx\r\n\
                 --b{level}\r\nContent-Type: message/rfc822\r\n\r\n{message}\r\n--b{level}--\r\n"
            );
        }
        message
    }

    #[test]
    fn the_fixture_gives_headers_a_body_with_its_picture_and_the_invoice()
    -> Result<(), Box<dyn Error>> {
        let path =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../tests/fixtures/docs/mail.eml");

        let (dir, output) = unpacked(&fs::read(path)?)?;

        assert_eq!(
            output.headers.from.as_deref(),
            Some("Example Heating <service@example.org>")
        );
        assert_eq!(output.headers.to, ["household@example.org"]);
        assert!(
            output
                .headers
                .date
                .as_deref()
                .is_some_and(|d| d.starts_with("2026-01-01T09:00:00"))
        );
        let names: Vec<_> = output
            .attachments
            .iter()
            .map(|a| (a.filename.as_str(), a.mime.as_str()))
            .collect();
        assert_eq!(names, [("invoice.pdf", "application/pdf")]);
        let body = fs::read_to_string(dir.path().join(output.body_html_path.unwrap_or_default()))?;
        assert!(body.contains("data:image/png;base64,"));
        assert!(!body.contains("cid:"));
        Ok(())
    }

    #[test]
    fn a_plain_text_message_has_an_html_body() -> Result<(), Box<dyn Error>> {
        let (dir, output) = unpacked(b"From: a@example.org\r\nTo: b@example.org\r\n\r\na < b\r\n")?;

        let body = fs::read_to_string(dir.path().join(output.body_html_path.unwrap_or_default()))?;

        assert!(body.contains("a &lt; b"), "{body}");
        assert_eq!(output.attachments, Vec::new());
        Ok(())
    }

    #[test]
    fn an_attached_message_is_one_attachment() -> Result<(), Box<dyn Error>> {
        let (_dir, output) = unpacked(nested(1).as_bytes())?;

        assert_eq!(output.attachments.len(), 1);
        assert_eq!(output.attachments[0].mime, "message/rfc822");
        Ok(())
    }

    #[test]
    fn messages_nested_past_the_depth_are_refused() -> Result<(), Box<dyn Error>> {
        assert!(unpacked(nested(3).as_bytes()).is_ok());
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());
        let sha = put(&store, nested(4).as_bytes())?;

        let answer = unpack(&store, &sha, LIMIT);

        assert!(matches!(
            answer,
            Err(EngineError::Refused(RefusalCode::AttachmentDepth))
        ));
        Ok(())
    }

    #[test]
    fn a_blob_that_is_no_message_is_a_bad_argument() -> Result<(), Box<dyn Error>> {
        let dir = tempfile::tempdir()?;
        let store = Store::new(dir.path());
        let sha = put(&store, b"%PDF-1.7\n%%EOF\n")?;

        let answer = unpack(&store, &sha, LIMIT);

        assert_eq!(answer.err().map(|e| e.exit_code()), Some(2));
        Ok(())
    }
}
