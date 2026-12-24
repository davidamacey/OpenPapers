//! The sniffing table over the synthetic fixtures (`tests/fixtures/docs/`).

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fs;
    use std::io::Write;
    use std::path::PathBuf;

    use papers_core::contract::Kind;
    use papers_core::{EngineError, RefusalCode};
    use papers_sniff::{Format, check, sniff};

    fn fixture(name: &str) -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/docs")
            .join(name)
    }

    #[test]
    fn every_fixture_is_named_by_its_bytes() -> Result<(), Box<dyn Error>> {
        let table = [
            ("report.pdf", Format::Pdf, Kind::Pdf),
            ("receipt.jpg", Format::Image, Kind::Image),
            ("letter.docx", Format::Office, Kind::Office),
            ("letter.odt", Format::Office, Kind::Office),
            ("budget.xlsx", Format::Office, Kind::Office),
            ("slides.pptx", Format::Office, Kind::Office),
            ("mail.eml", Format::Eml, Kind::Email),
            ("notes.md", Format::Text, Kind::Text),
        ];
        let dir = tempfile::tempdir()?;

        for (name, format, kind) in table {
            // A copy without its extension: only the bytes can tell.
            let nameless = dir.path().join("content");
            fs::copy(fixture(name), &nameless)?;
            let sniffed = sniff(&nameless)?;

            assert_eq!((sniffed.format, sniffed.kind), (format, kind), "{name}");
            check(&nameless, &sniffed)?;
        }
        Ok(())
    }

    #[test]
    fn a_web_page_after_blank_lines_is_html_not_plain_text() -> Result<(), Box<dyn Error>> {
        // Saved pages often start with empty lines (GovDocs1 000071.html, 000428.html).
        let dir = tempfile::tempdir()?;
        let page = dir.path().join("content");
        fs::write(
            &page,
            b"\r\n\r\n\t\t<!DOCTYPE html>\r\n<html><body>Notice</body></html>",
        )?;

        let sniffed = sniff(&page)?;

        assert_eq!(
            (sniffed.format, sniffed.mime.as_str()),
            (Format::Text, "text/html")
        );
        Ok(())
    }

    #[test]
    fn a_zip_bomb_and_a_cut_off_pdf_are_refused() {
        for (name, code) in [
            ("hostile/bomb.docx", RefusalCode::Bomb),
            ("hostile/truncated.pdf", RefusalCode::Truncated),
        ] {
            let path = fixture(name);

            let answer = sniff(&path).and_then(|sniffed| check(&path, &sniffed));

            assert!(
                matches!(answer, Err(EngineError::Refused(got)) if got == code),
                "{name}: {answer:?}"
            );
        }
    }

    #[test]
    fn compound_files_are_told_apart_by_their_streams() -> Result<(), Box<dyn Error>> {
        let dir = tempfile::tempdir()?;
        for (stream, format) in [
            ("/__properties_version1.0", Format::Msg),
            ("/WordDocument", Format::Office),
            ("/EncryptedPackage", Format::Office),
        ] {
            let path = dir.path().join("compound");
            let mut compound = cfb::create(&path)?;
            compound.create_stream(stream)?.write_all(b"x")?;
            compound.flush()?;
            drop(compound);

            let sniffed = sniff(&path)?;
            let checked = check(&path, &sniffed);

            assert_eq!(sniffed.format, format, "{stream}");
            assert_eq!(checked.is_err(), stream == "/EncryptedPackage", "{stream}");
        }
        Ok(())
    }
}
