//! Bounded ZIP central-directory precheck preventing oversized `mimetype` allocations (#812).
//!
//! `file-format` `0.29.0` reads uncompressed `"mimetype"` entries in `from_zip_reader` via
//! `vec![0; compressed_size as usize]` before reading bytes from the stream. A crafted small ZIP
//! whose central directory declares a multi-gigabyte stored `"mimetype"` entry can otherwise
//! trigger an out-of-memory abort before `read_exact` detects `UnexpectedEof`.

use std::io::{Read, Seek, SeekFrom};

const EOCD_SIGNATURE: &[u8] = b"PK\x05\x06";
const EOCD64_LOCATOR_SIGNATURE: &[u8] = b"PK\x06\x07";
const EOCD_MIN_SIZE: usize = 22;
const EOCD_MAX_SIZE: usize = EOCD_MIN_SIZE + (u16::MAX as usize);
const EOCD64_LOCATOR_SIZE: u64 = 20;
const ENTRY_LIMIT: usize = 4096;
const MAX_SAFE_MIMETYPE_BYTES: u32 = 4096;

/// Precheck disposition before delegating a `Read + Seek` stream to `file_format::FileFormat`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum ZipPrecheck {
    /// Safe to pass to `FileFormat::from_reader`.
    Proceed,
    /// Declared stored `"mimetype"` entry exceeds stream bounds (corrupt / crafted archive).
    CorruptMimetype,
    /// Valid stored `"mimetype"` entry exceeds `4096` bytes and can only match generic `Zip`.
    OversizedGenericZip,
}

fn read_zip64_directory<R: Read + Seek>(reader: &mut R, eocd_offset: u64) -> Option<(usize, u64)> {
    let loc_off = eocd_offset - EOCD64_LOCATOR_SIZE;
    let mut loc = [0_u8; 16];
    reader.seek(SeekFrom::Start(loc_off)).ok()?;
    reader.read_exact(&mut loc).ok()?;
    if &loc[..4] != EOCD64_LOCATOR_SIGNATURE {
        return None;
    }
    let eocd64_off = u64::from_le_bytes(loc[8..16].try_into().ok()?);
    let hdr_off = eocd64_off.checked_add(32)?;
    let mut hdr64 = [0_u8; 24];
    reader.seek(SeekFrom::Start(hdr_off)).ok()?;
    reader.read_exact(&mut hdr64).ok()?;
    let count =
        usize::try_from(u64::from_le_bytes(hdr64[0..8].try_into().ok()?)).unwrap_or(ENTRY_LIMIT);
    let socd = u64::from_le_bytes(hdr64[16..24].try_into().ok()?);
    Some((count.min(ENTRY_LIMIT), socd))
}

fn locate_central_directory<R: Read + Seek>(
    reader: &mut R,
    stream_len: u64,
) -> Option<(usize, u64)> {
    if stream_len < EOCD_MIN_SIZE as u64 {
        return None;
    }
    let mut magic = [0_u8; 2];
    reader.seek(SeekFrom::Start(0)).ok()?;
    reader.read_exact(&mut magic).ok()?;
    if &magic != b"PK" {
        return None;
    }

    let tail_len = usize::try_from(stream_len.min(EOCD_MAX_SIZE as u64)).unwrap_or(EOCD_MAX_SIZE);
    let tail_offset = stream_len - (tail_len as u64);
    reader.seek(SeekFrom::Start(tail_offset)).ok()?;
    let mut tail = vec![0_u8; tail_len];
    reader.read_exact(&mut tail).ok()?;
    let rel_eocd = tail.windows(4).rposition(|w| w == EOCD_SIGNATURE)?;
    let eocd_offset = tail_offset + (rel_eocd as u64);

    if let Some(dir64) = (eocd_offset >= EOCD64_LOCATOR_SIZE)
        .then(|| read_zip64_directory(reader, eocd_offset))
        .flatten()
    {
        return Some(dir64);
    }

    let eocd_slice = tail.get(rel_eocd..rel_eocd + EOCD_MIN_SIZE)?;
    let count = usize::from(u16::from_le_bytes([eocd_slice[10], eocd_slice[11]]));
    let socd = u64::from(u32::from_le_bytes([
        eocd_slice[16],
        eocd_slice[17],
        eocd_slice[18],
        eocd_slice[19],
    ]));
    Some((count.min(ENTRY_LIMIT), socd))
}

fn inspect_zip_central_dir<R: Read + Seek>(reader: &mut R, stream_len: u64) -> Option<ZipPrecheck> {
    let (count, socd) = locate_central_directory(reader, stream_len)?;
    reader.seek(SeekFrom::Start(socd)).ok()?;
    let mut cdfh = [0_u8; 46];
    for _ in 0..count {
        reader.read_exact(&mut cdfh).ok()?;
        let compression_method = u16::from_le_bytes([cdfh[10], cdfh[11]]);
        let comp = u32::from_le_bytes([cdfh[20], cdfh[21], cdfh[22], cdfh[23]]);
        let uncomp = u32::from_le_bytes([cdfh[24], cdfh[25], cdfh[26], cdfh[27]]);
        let name_len = u16::from_le_bytes([cdfh[28], cdfh[29]]);
        let extra_len = u16::from_le_bytes([cdfh[30], cdfh[31]]);
        let comment_len = u16::from_le_bytes([cdfh[32], cdfh[33]]);
        let local_off = u32::from_le_bytes([cdfh[42], cdfh[43], cdfh[44], cdfh[45]]);

        if name_len == 8 && (compression_method == 0 || comp == uncomp) {
            let mut name = [0_u8; 8];
            reader.read_exact(&mut name).ok()?;
            if &name == b"mimetype" {
                let declared_len = comp.max(uncomp);
                let needed = u64::from(local_off)
                    .saturating_add(38)
                    .saturating_add(u64::from(declared_len));
                if needed > stream_len {
                    return Some(ZipPrecheck::CorruptMimetype);
                }
                if declared_len > MAX_SAFE_MIMETYPE_BYTES {
                    return Some(ZipPrecheck::OversizedGenericZip);
                }
                if comp == uncomp {
                    return Some(ZipPrecheck::Proceed);
                }
            }
            reader
                .seek(SeekFrom::Current(
                    i64::from(extra_len) + i64::from(comment_len),
                ))
                .ok()?;
        } else {
            reader
                .seek(SeekFrom::Current(
                    i64::from(name_len) + i64::from(extra_len) + i64::from(comment_len),
                ))
                .ok()?;
        }
    }
    Some(ZipPrecheck::Proceed)
}

/// Inspect a `Read + Seek` stream for crafted oversized ZIP `"mimetype"` central-directory entries
/// and rewind the stream cursor to byte `0`.
pub(crate) fn precheck_zip_mimetype<R: Read + Seek>(
    reader: &mut R,
    stream_len: u64,
) -> ZipPrecheck {
    let outcome = inspect_zip_central_dir(reader, stream_len).unwrap_or(ZipPrecheck::Proceed);
    let _ = reader.seek(SeekFrom::Start(0));
    outcome
}

#[cfg(test)]
pub(crate) mod tests {
    use std::env;
    use std::fs;
    use std::sync::atomic::{AtomicU64, Ordering};

    use crate::file_format_backend::{classify_file_format_buffer, classify_file_format_path};

    static ZIP_TEST_SEQ: AtomicU64 = AtomicU64::new(0);

    fn crc32(bytes: &[u8]) -> u32 {
        let mut crc = 0xFFFF_FFFF_u32;
        for &b in bytes {
            crc ^= u32::from(b);
            for _ in 0..8 {
                let mask = (crc & 1).wrapping_neg();
                crc = (crc >> 1) ^ (0xEDB8_8320 & mask);
            }
        }
        !crc
    }

    pub(crate) fn build_stored_zip(entries: &[(&str, &[u8])]) -> Vec<u8> {
        let mut out = Vec::new();
        let mut cd = Vec::new();
        for &(name, data) in entries {
            let local_off = u32::try_from(out.len()).unwrap_or(0);
            let name_b = name.as_bytes();
            let name_len = u16::try_from(name_b.len()).unwrap_or(0);
            let data_len = u32::try_from(data.len()).unwrap_or(0);
            let sum = crc32(data);

            out.extend_from_slice(b"PK\x03\x04\x14\x00\x00\x00\x00\x00\x00\x00\x00\x00");
            out.extend_from_slice(&sum.to_le_bytes());
            out.extend_from_slice(&data_len.to_le_bytes());
            out.extend_from_slice(&data_len.to_le_bytes());
            out.extend_from_slice(&name_len.to_le_bytes());
            out.extend_from_slice(&0_u16.to_le_bytes());
            out.extend_from_slice(name_b);
            out.extend_from_slice(data);

            cd.extend_from_slice(b"PK\x01\x02\x14\x00\x14\x00\x00\x00\x00\x00\x00\x00\x00\x00");
            cd.extend_from_slice(&sum.to_le_bytes());
            cd.extend_from_slice(&data_len.to_le_bytes());
            cd.extend_from_slice(&data_len.to_le_bytes());
            cd.extend_from_slice(&name_len.to_le_bytes());
            cd.extend_from_slice(&[0_u8; 12]);
            cd.extend_from_slice(&local_off.to_le_bytes());
            cd.extend_from_slice(name_b);
        }
        let cd_off = u32::try_from(out.len()).unwrap_or(0);
        let cd_len = u32::try_from(cd.len()).unwrap_or(0);
        let count = u16::try_from(entries.len()).unwrap_or(0);
        out.extend_from_slice(&cd);
        out.extend_from_slice(b"PK\x05\x06\x00\x00\x00\x00");
        out.extend_from_slice(&count.to_le_bytes());
        out.extend_from_slice(&count.to_le_bytes());
        out.extend_from_slice(&cd_len.to_le_bytes());
        out.extend_from_slice(&cd_off.to_le_bytes());
        out.extend_from_slice(&0_u16.to_le_bytes());
        out
    }

    fn build_zip64_corrupt_mimetype() -> Vec<u8> {
        let mut buf = Vec::new();
        buf.extend_from_slice(b"PK\x03\x04");
        buf.extend_from_slice(&[0_u8; 26]);
        buf.extend_from_slice(b"mimetype");

        let cd_off = u64::try_from(buf.len()).unwrap_or(0);
        buf.extend_from_slice(b"PK\x01\x02\x14\x00\x14\x00\x00\x00\x00\x00\x00\x00\x00\x00");
        buf.extend_from_slice(&0_u32.to_le_bytes());
        buf.extend_from_slice(&u32::MAX.to_le_bytes());
        buf.extend_from_slice(&u32::MAX.to_le_bytes());
        buf.extend_from_slice(&8_u16.to_le_bytes());
        buf.extend_from_slice(&[0_u8; 16]);
        buf.extend_from_slice(b"mimetype");

        let eocd64_off = u64::try_from(buf.len()).unwrap_or(0);
        buf.extend_from_slice(b"PK\x06\x06");
        buf.extend_from_slice(&[0_u8; 28]);
        buf.extend_from_slice(&1_u64.to_le_bytes());
        buf.extend_from_slice(&54_u64.to_le_bytes());
        buf.extend_from_slice(&cd_off.to_le_bytes());

        buf.extend_from_slice(b"PK\x06\x07\x00\x00\x00\x00");
        buf.extend_from_slice(&eocd64_off.to_le_bytes());
        buf.extend_from_slice(&1_u32.to_le_bytes());

        buf.extend_from_slice(b"PK\x05\x06");
        buf.extend_from_slice(&[0xFF_u8; 16]);
        buf.extend_from_slice(&0_u16.to_le_bytes());
        buf
    }

    #[test]
    fn crafted_zip_mimetype_allocation_guards() -> Result<(), Box<dyn std::error::Error>> {
        let seq = ZIP_TEST_SEQ.fetch_add(1, Ordering::Relaxed);
        let dir = env::temp_dir().join(format!("findfmt_zip_guard_{}_{seq}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir)?;

        // 1. Minimal 22-byte empty ZIP (`eocd_offset == 0 < EOCD64_LOCATOR_SIZE`) & truncated PK
        let empty_zip = build_stored_zip(&[]);
        assert_eq!(
            classify_file_format_buffer(&empty_zip),
            Some(("application/zip".to_owned(), "zip".to_owned()))
        );
        assert_eq!(
            classify_file_format_buffer(b"PK\x03\x04truncated_stream_without_any_eocd_record"),
            None
        );

        // 2. Crafted ZIP declaring 4 GiB stored `mimetype` after non-8 and 8-byte non-mimetype entries
        let mut crafted = build_stored_zip(&[
            ("notes.txt", b"ok"),
            ("not_mime", b"12345678"),
            ("mimetype", b"application/epub+zip"),
        ]);
        let mime_pos = crafted
            .windows(8)
            .rposition(|w| w == b"mimetype")
            .ok_or("central dir mimetype")?;
        crafted[mime_pos - 26..mime_pos - 22].copy_from_slice(&u32::MAX.to_le_bytes());
        crafted[mime_pos - 22..mime_pos - 18].copy_from_slice(&u32::MAX.to_le_bytes());
        assert_eq!(classify_file_format_buffer(&crafted), None);

        let crafted_path = dir.join("bomb.zip");
        fs::write(&crafted_path, &crafted)?;
        assert_eq!(classify_file_format_path(&crafted_path), None);

        // 3. Valid ZIP whose stored `mimetype` entry exceeds 4096 bytes resolves to generic `zip`
        let big_mime = vec![b'x'; 5000];
        let oversized_zip = build_stored_zip(&[("mimetype", &big_mime)]);
        assert_eq!(
            classify_file_format_buffer(&oversized_zip),
            Some(("application/zip".to_owned(), "zip".to_owned()))
        );
        let oversized_path = dir.join("big_mimetype.zip");
        fs::write(&oversized_path, &oversized_zip)?;
        assert_eq!(
            classify_file_format_path(&oversized_path),
            Some(("application/zip".to_owned(), "zip".to_owned()))
        );

        // 4. ZIP64 locator with oversized `mimetype` entry is also rejected without OOM
        let zip64_bomb = build_zip64_corrupt_mimetype();
        assert_eq!(classify_file_format_buffer(&zip64_bomb), None);

        // 5. Stored compression_method == 0 with mismatched comp != uncomp is also caught (#925)
        let mut stored_mismatch = build_stored_zip(&[("mimetype", b"application/epub+zip")]);
        let mm_pos = stored_mismatch
            .windows(8)
            .rposition(|w| w == b"mimetype")
            .ok_or("central dir mimetype mismatch")?;
        stored_mismatch[mm_pos - 22..mm_pos - 18].copy_from_slice(&u32::MAX.to_le_bytes());
        assert_eq!(classify_file_format_buffer(&stored_mismatch), None);

        // 6. Small mismatched `mimetype` followed by oversized equal-size `mimetype` is rejected
        let mut two_mimes =
            build_stored_zip(&[("mimetype", b"ab"), ("mimetype", b"application/epub+zip")]);
        let cd_start = two_mimes
            .windows(4)
            .position(|w| w == b"PK\x01\x02")
            .ok_or("cd start")?;
        let first_cd_pos = two_mimes[cd_start..]
            .windows(8)
            .position(|w| w == b"mimetype")
            .map(|p| p + cd_start)
            .ok_or("first cd mimetype")?;
        // Make first CD entry small mismatch (comp=1, uncomp=2)
        two_mimes[first_cd_pos - 26..first_cd_pos - 22].copy_from_slice(&1_u32.to_le_bytes());
        two_mimes[first_cd_pos - 22..first_cd_pos - 18].copy_from_slice(&2_u32.to_le_bytes());
        // Make second CD entry oversized equal-size (comp=u32::MAX, uncomp=u32::MAX)
        let second_cd_pos = two_mimes
            .windows(8)
            .rposition(|w| w == b"mimetype")
            .ok_or("second cd mimetype")?;
        two_mimes[second_cd_pos - 26..second_cd_pos - 22].copy_from_slice(&u32::MAX.to_le_bytes());
        two_mimes[second_cd_pos - 22..second_cd_pos - 18].copy_from_slice(&u32::MAX.to_le_bytes());
        assert_eq!(classify_file_format_buffer(&two_mimes), None);

        let _ = fs::remove_dir_all(&dir);
        Ok(())
    }
}
