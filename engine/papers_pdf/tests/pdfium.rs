//! The backend against the real library: fixtures, rotation, rendering and refusals.
//!
//! The library is found through `PAPERS_PDFIUM_DIR` or in `.claude/tmp/pdfium/lib` above this
//! folder (`scripts/fetch_pdfium.sh`). Without it these tests fail: they are never skipped.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fmt::Write;
    use std::fs;
    use std::path::{Path, PathBuf};

    use papers_core::{EngineError, RefusalCode};
    use papers_pdf::{PdfBackend, PdfiumBackend};

    fn backend() -> Result<PdfiumBackend, EngineError> {
        let folder = std::env::var_os("PAPERS_PDFIUM_DIR")
            .map(PathBuf::from)
            .or_else(|| {
                Path::new(env!("CARGO_MANIFEST_DIR"))
                    .ancestors()
                    .map(|dir| dir.join(".claude/tmp/pdfium/lib"))
                    .find(|dir| dir.is_dir())
            });
        PdfiumBackend::load(folder.as_deref())
    }

    fn fixture(name: &str) -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/docs")
            .join(name)
    }

    /// A one page PDF of 842 by 595 points turned by `rotate`, with `text` at (72, 500).
    fn one_page(rotate: u16, text: &str) -> String {
        let content = format!("BT /F1 12 Tf 72 500 Td ({text}) Tj ET");
        let objects = [
            "<< /Type /Catalog /Pages 2 0 R >>".to_owned(),
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>".to_owned(),
            format!(
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Rotate {rotate} \
                 /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
            ),
            format!(
                "<< /Length {} >>\nstream\n{content}\nendstream",
                content.len()
            ),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>".to_owned(),
        ];
        let mut pdf = "%PDF-1.7\n".to_owned();
        let mut offsets = Vec::new();
        for (object, n) in objects.iter().zip(1..) {
            offsets.push(pdf.len());
            let _ = write!(pdf, "{n} 0 obj\n{object}\nendobj\n");
        }
        let xref = pdf.len();
        let _ = write!(pdf, "xref\n0 6\n0000000000 65535 f \n");
        for offset in offsets {
            let _ = writeln!(pdf, "{offset:010} 00000 n ");
        }
        let _ = write!(
            pdf,
            "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
        );
        pdf
    }

    #[test]
    fn the_handbook_reads_line_by_line_inside_the_page() -> Result<(), Box<dyn Error>> {
        let backend = backend()?;
        let file = backend.open(&fixture("report.pdf"))?;

        let page = file.page_geometry(2)?;

        assert_eq!((page.n, page.rotation), (3, 0));
        assert_eq!(page.lines[0].t, "Garden");
        assert_eq!(
            page.lines[1].t,
            "The spare key for the garden shed hangs behind the blue rain barrel."
        );
        assert!(page.lines[0].b[1] < page.lines[1].b[1]);
        for line in &page.lines {
            let [x0, y0, x1, y1] = line.b;
            assert!(0.0 <= x0 && x0 < x1 && x1 <= 1.0, "{line:?}");
            assert!(0.0 <= y0 && y0 < y1 && y1 <= 1.0, "{line:?}");
        }
        Ok(())
    }

    #[test]
    fn a_turned_page_has_its_boxes_where_they_are_shown() -> Result<(), Box<dyn Error>> {
        let backend = backend()?;
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("turned.pdf");
        fs::write(&path, one_page(90, "Sideways words"))?;

        let file = backend.open(&path)?;
        let page = file.page_geometry(0)?;

        // Shown upright the page is 595 wide: the text runs down it, near the right edge.
        assert_eq!((page.w_pt.round(), page.h_pt.round()), (595.0, 842.0));
        assert_eq!(page.rotation, 90);
        assert_eq!(page.lines.len(), 1, "{:?}", page.lines);
        assert_eq!(page.lines[0].t, "Sideways words");
        let [x0, y0, x1, y1] = page.lines[0].b;
        assert!(
            (0.80..0.85).contains(&x0) && (0.84..0.90).contains(&x1),
            "{x0} {x1}"
        );
        assert!((0.07..0.10).contains(&y0) && y1 > 0.15, "{y0} {y1}");
        Ok(())
    }

    #[test]
    fn a_page_is_drawn_at_the_width_asked_for() -> Result<(), Box<dyn Error>> {
        let backend = backend()?;
        let file = backend.open(&fixture("report.pdf"))?;

        let picture = file.render(0, 1200)?;

        assert_eq!(picture.width(), 1200);
        // A4: 842 / 595 of the width.
        assert!(
            (1696..=1698).contains(&picture.height()),
            "{}",
            picture.height()
        );
        Ok(())
    }

    #[test]
    fn a_password_and_a_broken_file_are_refused() -> Result<(), Box<dyn Error>> {
        let backend = backend()?;
        let dir = tempfile::tempdir()?;
        let junk = dir.path().join("junk.pdf");
        fs::write(&junk, b"%PDF-1.7\nnothing here\n%%EOF\n")?;

        for (path, code) in [
            (fixture("hostile/encrypted.pdf"), RefusalCode::Encrypted),
            (junk, RefusalCode::Unreadable),
        ] {
            let answer = backend.open(&path).map(|file| file.page_count());

            assert!(
                matches!(answer, Err(EngineError::Refused(got)) if got == code),
                "{}: {answer:?}",
                path.display()
            );
        }
        Ok(())
    }
}
