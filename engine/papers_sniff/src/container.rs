//! The checks of ZIP and compound-file containers.

use std::fs::File;
use std::io::{self, BufReader, Read};
use std::path::Path;

use cfb::CompoundFile;
use papers_core::{EngineError, RefusalCode, Result};
use zip::ZipArchive;
use zip::result::ZipError;

use crate::{Container, Format, Sniffed};

/// More members than any document has.
const MAX_ENTRIES: usize = 50_000;
/// A ZIP may expand this many times its own size.
const MAX_RATIO: u64 = 100;
/// Expansion below this is accepted whatever the ratio.
const FLOOR: u64 = 50 * 1024 * 1024;
/// Expansion above this is refused whatever the ratio.
const CEILING: u64 = 1024 * 1024 * 1024;

/// Refuses a ZIP that expands too far. The sizes the archive declares are not trusted: every member
/// is decompressed and counted, up to the limit.
pub(crate) fn check_zip(path: &Path) -> Result<()> {
    let file = File::open(path).map_err(EngineError::io("open the file"))?;
    let size = file
        .metadata()
        .map_err(EngineError::io("stat the file"))?
        .len();
    let mut archive = ZipArchive::new(BufReader::new(file)).map_err(|_| RefusalCode::Unreadable)?;
    if archive.len() > MAX_ENTRIES {
        return Err(RefusalCode::Bomb.into());
    }
    let limit = size.saturating_mul(MAX_RATIO).clamp(FLOOR, CEILING);
    let mut total = 0_u64;
    for index in 0..archive.len() {
        let member = match archive.by_index(index) {
            Ok(member) => member,
            Err(ZipError::UnsupportedArchive(ZipError::PASSWORD_REQUIRED)) => {
                return Err(RefusalCode::Encrypted.into());
            }
            Err(_) => return Err(RefusalCode::Unreadable.into()),
        };
        let counted = io::copy(&mut member.take(limit - total + 1), &mut io::sink())
            .map_err(|_| RefusalCode::Unreadable)?;
        total += counted;
        if total > limit {
            return Err(RefusalCode::Bomb.into());
        }
    }
    Ok(())
}

fn open_cfb(path: &Path) -> Result<CompoundFile<File>> {
    cfb::open(path).map_err(|_| RefusalCode::Unreadable.into())
}

/// An encrypted OOXML file is a compound file around an `EncryptedPackage` stream.
pub(crate) fn check_cfb(path: &Path) -> Result<()> {
    if open_cfb(path)?.exists("/EncryptedPackage") {
        Err(RefusalCode::Encrypted.into())
    } else {
        Ok(())
    }
}

/// The stream names of the Office binary formats and of Outlook messages (MS-DOC, MS-XLS, MS-PPT,
/// MS-OXMSG).
pub(crate) fn sniff_cfb(path: &Path) -> Result<Sniffed> {
    let compound = open_cfb(path)?;
    let found = [
        (
            "/EncryptedPackage",
            Format::Office,
            "application/x-ole-storage",
        ),
        (
            "/__properties_version1.0",
            Format::Msg,
            "application/vnd.ms-outlook",
        ),
        ("/WordDocument", Format::Office, "application/msword"),
        ("/Workbook", Format::Office, "application/vnd.ms-excel"),
        ("/Book", Format::Office, "application/vnd.ms-excel"),
        (
            "/PowerPoint Document",
            Format::Office,
            "application/vnd.ms-powerpoint",
        ),
    ]
    .into_iter()
    .find(|(stream, _, _)| compound.exists(stream));
    Ok(match found {
        Some((_, format, mime)) => Sniffed::new(format, mime, Container::Cfb),
        None => Sniffed::new(Format::Other, "application/x-ole-storage", Container::Cfb),
    })
}
