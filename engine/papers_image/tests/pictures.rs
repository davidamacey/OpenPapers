//! Loading, resizing, encoding and hashing over generated pictures and the receipt fixture.

#[cfg(test)]
mod tests {
    use std::error::Error;
    use std::fs;
    use std::path::PathBuf;

    use image::{Rgb, RgbImage};
    use papers_core::{EngineError, RefusalCode};
    use papers_image::{load, phash, shrink_to_width, write_jpeg};

    fn gradient(width: u32, height: u32) -> RgbImage {
        RgbImage::from_fn(width, height, |x, y| {
            let v = u8::try_from(u32::midpoint(x * 255 / width, y * 255 / height)).unwrap_or(255);
            Rgb([v, v, v])
        })
    }

    #[test]
    fn shrinking_keeps_the_shape_and_never_enlarges() -> Result<(), Box<dyn Error>> {
        let picture = gradient(1000, 500);

        assert_eq!(shrink_to_width(&picture, 320)?.dimensions(), (320, 160));
        assert_eq!(shrink_to_width(&picture, 2000)?.dimensions(), (1000, 500));
        Ok(())
    }

    fn receipt() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../tests/fixtures/docs/receipt.jpg")
    }

    // A picture with detail: on a smooth ramp almost every coefficient of the transform is zero and
    // the hash is noise.
    #[test]
    fn a_near_copy_has_a_near_hash_and_another_picture_does_not() -> Result<(), Box<dyn Error>> {
        let picture = load(&receipt())?;
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("p.jpg");
        let mut bytes = Vec::new();
        write_jpeg(&shrink_to_width(&picture, picture.width() / 2)?, &mut bytes)?;
        fs::write(&path, bytes)?;
        let other = RgbImage::from_fn(400, 300, |x, y| {
            if (x / 40 + y / 40) % 2 == 0 {
                Rgb([0, 0, 0])
            } else {
                Rgb([255, 255, 255])
            }
        });

        let near = (phash(&picture) ^ phash(&load(&path)?)).count_ones();
        let far = (phash(&picture) ^ phash(&other)).count_ones();

        assert!(near <= 6, "near {near}");
        assert!(far >= 20, "near {near}, far {far}");
        Ok(())
    }

    #[test]
    fn a_picture_wider_than_the_limit_is_refused() -> Result<(), Box<dyn Error>> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("wide.png");
        RgbImage::new(20_001, 1).save(&path)?;

        let answer = load(&path);

        assert!(matches!(
            answer,
            Err(EngineError::Refused(RefusalCode::TooLarge))
        ));
        Ok(())
    }

    #[test]
    fn the_receipt_fixture_loads() -> Result<(), Box<dyn Error>> {
        let picture = load(&receipt())?;

        assert!(picture.width() > 100 && picture.height() > 100);
        Ok(())
    }
}
