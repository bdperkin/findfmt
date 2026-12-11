//! Strict RFC 8259 JSON string literal and UTF-16 surrogate escape decoder (#111).

fn take_byte(bytes: &[u8], pos: &mut usize, expected: u8) -> Option<()> {
    if bytes.get(*pos).copied() == Some(expected) {
        *pos += 1;
        Some(())
    } else {
        None
    }
}

fn parse_hex4(bytes: &[u8], pos: &mut usize) -> Option<u16> {
    let slice = bytes.get(*pos..*pos + 4)?;
    let mut value = 0_u16;
    for &b in slice {
        let digit = match b {
            b'0'..=b'9' => u16::from(b - b'0'),
            b'a'..=b'f' => u16::from(b - b'a') + 10,
            b'A'..=b'F' => u16::from(b - b'A') + 10,
            _ => return None,
        };
        value = (value << 4) | digit;
    }
    *pos += 4;
    Some(value)
}

fn parse_unicode_escape(bytes: &[u8], pos: &mut usize) -> Option<char> {
    let first = parse_hex4(bytes, pos)?;
    if (0xD800..=0xDBFF).contains(&first) {
        take_byte(bytes, pos, b'\\')?;
        take_byte(bytes, pos, b'u')?;
        let second = parse_hex4(bytes, pos)?;
        if !(0xDC00..=0xDFFF).contains(&second) {
            return None;
        }
        let code = 0x1_0000 + ((u32::from(first - 0xD800) << 10) | u32::from(second - 0xDC00));
        return char::from_u32(code);
    }
    char::from_u32(u32::from(first))
}

/// Parse a double-quoted RFC 8259 JSON string at `*pos`, advancing `*pos` past the closing quote.
pub(crate) fn parse_json_string(bytes: &[u8], pos: &mut usize) -> Option<String> {
    take_byte(bytes, pos, b'"')?;
    let mut out = String::new();
    while *pos < bytes.len() {
        let b = bytes[*pos];
        if b == b'"' {
            *pos += 1;
            return Some(out);
        }
        if b == b'\\' {
            *pos += 1;
            let esc = *bytes.get(*pos)?;
            *pos += 1;
            let ch = match esc {
                b'"' => '"',
                b'\\' => '\\',
                b'/' => '/',
                b'b' => '\u{0008}',
                b'f' => '\u{000C}',
                b'n' => '\n',
                b'r' => '\r',
                b't' => '\t',
                b'u' => parse_unicode_escape(bytes, pos)?,
                _ => return None,
            };
            out.push(ch);
        } else if b < 0x20 {
            return None;
        } else {
            let start = *pos;
            while let Some(&cur) = bytes.get(*pos)
                && cur >= 0x20
                && cur != b'"'
                && cur != b'\\'
            {
                *pos += 1;
            }
            let chunk = std::str::from_utf8(&bytes[start..*pos]).ok()?;
            out.push_str(chunk);
        }
    }
    None
}
