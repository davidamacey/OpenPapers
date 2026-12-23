//! `geometry.json.zst`, written page by page so a long document is never all in memory.

use std::io::Write;

use papers_core::contract::GeometryPage;
use papers_core::{EngineError, Result};
use zstd::stream::write::Encoder;

const LEVEL: i32 = 9;

/// Writes a [`Geometry`](papers_core::contract::Geometry) document as zstd-compressed JSON.
pub struct GeometryWriter<W: Write> {
    out: Encoder<'static, W>,
    pages: u32,
}

impl<W: Write> GeometryWriter<W> {
    /// Starts the document.
    ///
    /// # Errors
    ///
    /// An I/O error.
    pub fn new(out: W) -> Result<Self> {
        let mut out = Encoder::new(out, LEVEL).map_err(EngineError::io("start the geometry"))?;
        out.write_all(b"{\"pages\":[")
            .map_err(EngineError::io("write the geometry"))?;
        Ok(Self { out, pages: 0 })
    }

    /// Adds one page.
    ///
    /// # Errors
    ///
    /// An I/O or encoding error.
    pub fn page(&mut self, page: &GeometryPage) -> Result<()> {
        if self.pages > 0 {
            self.out
                .write_all(b",")
                .map_err(EngineError::io("write the geometry"))?;
        }
        self.pages += 1;
        serde_json::to_writer(&mut self.out, page)
            .map_err(|error| EngineError::internal("write the geometry", error))
    }

    /// Ends the document and gives the writer back.
    ///
    /// # Errors
    ///
    /// An I/O error.
    pub fn finish(mut self) -> Result<W> {
        self.out
            .write_all(b"]}")
            .map_err(EngineError::io("write the geometry"))?;
        self.out
            .finish()
            .map_err(EngineError::io("end the geometry"))
    }
}

#[cfg(test)]
mod tests {
    use papers_core::contract::{Geometry, GeometryPage};

    use super::GeometryWriter;

    #[test]
    fn what_is_written_reads_back_as_a_geometry() -> Result<(), Box<dyn std::error::Error>> {
        let page = |n| GeometryPage {
            n,
            w_pt: 100.0,
            h_pt: 200.0,
            rotation: 90,
            lines: Vec::new(),
        };
        let mut writer = GeometryWriter::new(Vec::new())?;
        writer.page(&page(1))?;
        writer.page(&page(2))?;

        let bytes = writer.finish()?;
        let read: Geometry = serde_json::from_slice(&zstd::decode_all(bytes.as_slice())?)?;

        assert_eq!(
            read,
            Geometry {
                pages: vec![page(1), page(2)]
            }
        );
        Ok(())
    }
}
