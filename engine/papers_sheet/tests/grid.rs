//! The grid of a workbook: what each cell reads as, and the bounds on a hostile one.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fmt::Write as _;
    use std::fs::File;
    use std::io::Write;
    use std::path::{Path, PathBuf};

    use papers_core::contract::{Sheet, SheetGrid};
    use papers_core::{EngineError, RefusalCode};
    use tempfile::TempDir;
    use zip::ZipWriter;
    use zip::write::SimpleFileOptions;

    const XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    const ODS: &str = "application/vnd.oasis.opendocument.spreadsheet";

    fn fixture(name: &str) -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/docs")
            .join(name)
    }

    fn zipped(folder: &TempDir, parts: &[(&str, &str)]) -> Result<PathBuf, Box<dyn Error>> {
        let path = folder.path().join("book");
        let mut zip = ZipWriter::new(File::create(&path)?);
        for (name, content) in parts {
            zip.start_file(*name, SimpleFileOptions::default())?;
            zip.write_all(content.as_bytes())?;
        }
        zip.finish()?;
        Ok(path)
    }

    /// A workbook with the given `<sheetData>` content in each sheet; style 1 is a date (number
    /// format 14) and style 2 a duration (46).
    fn xlsx(folder: &TempDir, sheets: &[(&str, &str)]) -> Result<PathBuf, Box<dyn Error>> {
        let main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
        let rels = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
        let package = "http://schemas.openxmlformats.org/package/2006/relationships";
        let mut list = String::new();
        let mut links = String::new();
        let mut parts = Vec::new();
        for (index, (name, data)) in sheets.iter().enumerate() {
            let n = index + 1;
            write!(
                list,
                r#"<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>"#
            )?;
            write!(
                links,
                r#"<Relationship Id="rId{n}" Type="{rels}/worksheet" Target="worksheets/sheet{n}.xml"/>"#
            )?;
            parts.push((
                format!("xl/worksheets/sheet{n}.xml"),
                format!(r#"<worksheet xmlns="{main}"><sheetData>{data}</sheetData></worksheet>"#),
            ));
        }
        write!(
            links,
            r#"<Relationship Id="rId999" Type="{rels}/styles" Target="styles.xml"/>"#
        )?;
        parts.push((
            "_rels/.rels".to_owned(),
            format!(
                r#"<Relationships xmlns="{package}"><Relationship Id="rId1" Type="{rels}/officeDocument" Target="xl/workbook.xml"/></Relationships>"#
            ),
        ));
        parts.push((
            "xl/workbook.xml".to_owned(),
            format!(
                r#"<workbook xmlns="{main}" xmlns:r="{rels}"><sheets>{list}</sheets></workbook>"#
            ),
        ));
        parts.push((
            "xl/_rels/workbook.xml.rels".to_owned(),
            format!(r#"<Relationships xmlns="{package}">{links}</Relationships>"#),
        ));
        parts.push((
            "xl/styles.xml".to_owned(),
            format!(
                r#"<styleSheet xmlns="{main}"><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="46"/></cellXfs></styleSheet>"#
            ),
        ));
        let parts: Vec<(&str, &str)> = parts
            .iter()
            .map(|(name, content)| (name.as_str(), content.as_str()))
            .collect();
        zipped(folder, &parts)
    }

    fn text_cell(at: &str, text: &str) -> String {
        format!(r#"<c r="{at}" t="inlineStr"><is><t>{text}</t></is></c>"#)
    }

    fn read(path: &Path, mime: &str) -> Result<SheetGrid, EngineError> {
        papers_sheet::read(path, mime)
    }

    fn only(grid: &SheetGrid) -> &Sheet {
        assert_eq!(grid.sheets.len(), 1, "{grid:?}");
        &grid.sheets[0]
    }

    #[test]
    fn the_fixture_budget_reads_as_it_is_shown() -> Result<(), Box<dyn Error>> {
        let grid = read(&fixture("budget.xlsx"), XLSX)?;

        let sheet = only(&grid);
        assert_eq!(sheet.name, "Budget");
        assert_eq!(sheet.rows.len(), 6);
        assert_eq!(sheet.rows[0], ["Category", "Monthly"]);
        assert_eq!(sheet.rows[1], ["Groceries", "620"]);
        assert_eq!((sheet.total_rows, sheet.total_columns), (6, 2));
        Ok(())
    }

    #[test]
    fn each_kind_of_cell_has_its_text_and_its_place() -> Result<(), Box<dyn Error>> {
        let folder = tempfile::tempdir()?;
        let cells = concat!(
            r#"<row r="2"><c r="B2"><v>0.30000000000000004</v></c><c r="C2" t="b"><v>1</v></c>"#,
            r##"<c r="D2" t="e"><v>#DIV/0!</v></c><c r="E2" s="1"><v>45658</v></c>"##,
            r#"<c r="F2" s="1"><v>45658.5</v></c><c r="G2" s="2"><v>1.5</v></c>"#,
            r#"<c r="H2"><v>-0</v></c><c r="I2" t="str"><v></v></c></row>"#,
        );
        let path = xlsx(&folder, &[("One", cells)])?;

        let grid = read(&path, XLSX)?;

        let sheet = only(&grid);
        assert_eq!(sheet.rows.len(), 2);
        assert_eq!(sheet.rows[0], Vec::<String>::new());
        assert_eq!(
            sheet.rows[1],
            [
                "",
                "0.3",
                "TRUE",
                "#DIV/0!",
                "2025-01-01",
                "2025-01-01 12:00:00",
                "36:00:00",
                "0"
            ]
        );
        assert_eq!((sheet.total_rows, sheet.total_columns), (2, 8));
        Ok(())
    }

    #[test]
    fn a_sheet_is_cut_to_10000_rows_and_200_columns_and_says_how_big_it_is()
    -> Result<(), Box<dyn Error>> {
        let folder = tempfile::tempdir()?;
        // The last cell Excel has: a dense grid up to it would be 17 thousand million cells.
        let data = format!(
            r#"<row r="1">{}{}{}</row><row r="10001">{}</row><row r="1048576">{}</row>"#,
            text_cell("A1", "kept"),
            text_cell("GR1", "column 200"),
            text_cell("GS1", "column 201"),
            text_cell("A10001", "row 10001"),
            text_cell("XFD1048576", "far"),
        );
        let path = xlsx(&folder, &[("Wide", &data)])?;

        let grid = read(&path, XLSX)?;

        let sheet = only(&grid);
        assert_eq!(sheet.rows.len(), 1);
        assert_eq!(sheet.rows[0].len(), 200);
        assert_eq!(sheet.rows[0][199], "column 200");
        assert_eq!((sheet.total_rows, sheet.total_columns), (1_048_576, 16_384));
        Ok(())
    }

    #[test]
    fn a_long_cell_is_clipped_and_the_grid_has_a_size_bound() -> Result<(), Box<dyn Error>> {
        let folder = tempfile::tempdir()?;
        let long = "é".repeat(5_000);
        let mut data = String::new();
        for row in 1..=10_000 {
            write!(
                data,
                r#"<row r="{row}">{}</row>"#,
                text_cell(&format!("A{row}"), &long)
            )?;
        }
        let path = xlsx(&folder, &[("Long", &data)])?;

        let grid = read(&path, XLSX)?;

        let sheet = only(&grid);
        assert_eq!(sheet.rows[0][0].chars().count(), 2_000);
        assert!(sheet.rows[0][0].ends_with('…'));
        let bytes: usize = sheet.rows.iter().flatten().map(String::len).sum();
        assert!(bytes <= 20 * 1024 * 1024, "{bytes}");
        assert!(sheet.rows.len() < 10_000);
        assert_eq!(sheet.total_rows, 10_000);
        Ok(())
    }

    #[test]
    fn at_most_100_sheets_are_read_and_each_has_its_share() -> Result<(), Box<dyn Error>> {
        let folder = tempfile::tempdir()?;
        let cell = format!(r#"<row r="1">{}</row>"#, text_cell("A1", "x"));
        let names: Vec<String> = (1..=101).map(|n| format!("S{n}")).collect();
        let sheets: Vec<(&str, &str)> = names
            .iter()
            .map(|name| (name.as_str(), cell.as_str()))
            .collect();
        let path = xlsx(&folder, &sheets)?;

        let grid = read(&path, XLSX)?;

        assert_eq!(grid.sheets.len(), 100);
        assert!(grid.sheets.iter().all(|sheet| sheet.rows == [["x"]]));
        Ok(())
    }

    #[test]
    fn an_opendocument_spreadsheet_keeps_its_places() -> Result<(), Box<dyn Error>> {
        let folder = tempfile::tempdir()?;
        let content = concat!(
            r#"<?xml version="1.0"?><office:document-content "#,
            r#"xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" "#,
            r#"xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" "#,
            r#"xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">"#,
            r#"<office:body><office:spreadsheet><table:table table:name="Plan">"#,
            r#"<table:table-row><table:table-cell/></table:table-row>"#,
            r#"<table:table-row><table:table-cell/>"#,
            r#"<table:table-cell office:value-type="float" office:value="7"><text:p>7</text:p>"#,
            r#"</table:table-cell></table:table-row></table:table>"#,
            r#"</office:spreadsheet></office:body></office:document-content>"#,
        );
        let manifest = concat!(
            r#"<?xml version="1.0"?><manifest:manifest "#,
            r#"xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>"#,
        );
        let path = zipped(
            &folder,
            &[
                ("mimetype", ODS),
                ("content.xml", content),
                ("META-INF/manifest.xml", manifest),
            ],
        )?;

        let grid = read(&path, ODS)?;

        let sheet = only(&grid);
        assert_eq!(sheet.name, "Plan");
        assert_eq!(sheet.rows, [vec![], vec![String::new(), "7".to_owned()]]);
        assert_eq!((sheet.total_rows, sheet.total_columns), (2, 2));
        Ok(())
    }

    #[test]
    fn what_is_no_workbook_is_refused() {
        for (name, mime) in [
            ("report.pdf", "application/pdf"),
            ("report.pdf", XLSX),
            ("letter.docx", XLSX),
            ("budget.xlsx", "application/vnd.ms-excel"),
        ] {
            let answer = read(&fixture(name), mime);

            assert!(
                matches!(answer, Err(EngineError::Refused(RefusalCode::Unreadable))),
                "{name} as {mime}: {answer:?}"
            );
        }
    }
}
