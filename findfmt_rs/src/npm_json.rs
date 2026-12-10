//! Minimal strict RFC 8259 JSON parser for `package.json` `files` and `main` fields (#111).

const MAX_JSON_DEPTH: usize = 64;

struct JsonScanner<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonScanner<'a> {
    const fn new(text: &'a str) -> Self {
        Self {
            bytes: text.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while let Some(&b) = self.bytes.get(self.pos)
            && matches!(b, b' ' | b'\t' | b'\n' | b'\r')
        {
            self.pos += 1;
        }
    }

    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.pos).copied()
    }

    fn take_byte(&mut self, expected: u8) -> Option<()> {
        if self.peek() == Some(expected) {
            self.pos += 1;
            Some(())
        } else {
            None
        }
    }

    fn parse_hex4(&mut self) -> Option<u16> {
        let slice = self.bytes.get(self.pos..self.pos + 4)?;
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
        self.pos += 4;
        Some(value)
    }

    fn parse_unicode_escape(&mut self) -> Option<char> {
        let first = self.parse_hex4()?;
        if (0xD800..=0xDBFF).contains(&first) {
            self.take_byte(b'\\')?;
            self.take_byte(b'u')?;
            let second = self.parse_hex4()?;
            if !(0xDC00..=0xDFFF).contains(&second) {
                return None;
            }
            let code = 0x1_0000 + ((u32::from(first - 0xD800) << 10) | u32::from(second - 0xDC00));
            return char::from_u32(code);
        }
        char::from_u32(u32::from(first))
    }

    fn parse_string(&mut self) -> Option<String> {
        self.take_byte(b'"')?;
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            if b == b'"' {
                self.pos += 1;
                return Some(out);
            }
            if b == b'\\' {
                self.pos += 1;
                let esc = *self.bytes.get(self.pos)?;
                self.pos += 1;
                let ch = match esc {
                    b'"' => '"',
                    b'\\' => '\\',
                    b'/' => '/',
                    b'b' => '\u{0008}',
                    b'f' => '\u{000C}',
                    b'n' => '\n',
                    b'r' => '\r',
                    b't' => '\t',
                    b'u' => self.parse_unicode_escape()?,
                    _ => return None,
                };
                out.push(ch);
            } else if b < 0x20 {
                return None;
            } else {
                let start = self.pos;
                while let Some(&cur) = self.bytes.get(self.pos)
                    && cur >= 0x20
                    && cur != b'"'
                    && cur != b'\\'
                {
                    self.pos += 1;
                }
                let chunk = std::str::from_utf8(&self.bytes[start..self.pos]).ok()?;
                out.push_str(chunk);
            }
        }
        None
    }

    fn skip_digits(&mut self) -> Option<()> {
        let start = self.pos;
        while let Some(&b) = self.bytes.get(self.pos)
            && b.is_ascii_digit()
        {
            self.pos += 1;
        }
        (self.pos > start).then_some(())
    }

    fn skip_number(&mut self) -> Option<()> {
        if self.peek() == Some(b'-') {
            self.pos += 1;
        }
        match self.peek()? {
            b'0' => self.pos += 1,
            b'1'..=b'9' => self.skip_digits()?,
            _ => return None,
        }
        if self.peek() == Some(b'.') {
            self.pos += 1;
            self.skip_digits()?;
        }
        if matches!(self.peek(), Some(b'e' | b'E')) {
            self.pos += 1;
            if matches!(self.peek(), Some(b'+' | b'-')) {
                self.pos += 1;
            }
            self.skip_digits()?;
        }
        Some(())
    }

    fn skip_literal(&mut self, lit: &[u8]) -> Option<()> {
        if self.bytes.get(self.pos..self.pos + lit.len()) == Some(lit) {
            self.pos += lit.len();
            Some(())
        } else {
            None
        }
    }

    fn skip_array(&mut self, depth: usize) -> Option<()> {
        self.take_byte(b'[')?;
        self.skip_ws();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Some(());
        }
        loop {
            self.skip_value(depth + 1)?;
            self.skip_ws();
            match self.peek()? {
                b',' => {
                    self.pos += 1;
                    self.skip_ws();
                }
                b']' => {
                    self.pos += 1;
                    return Some(());
                }
                _ => return None,
            }
        }
    }

    fn skip_object(&mut self, depth: usize) -> Option<()> {
        self.take_byte(b'{')?;
        self.skip_ws();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Some(());
        }
        loop {
            let _ = self.parse_string()?;
            self.skip_ws();
            self.take_byte(b':')?;
            self.skip_ws();
            self.skip_value(depth + 1)?;
            self.skip_ws();
            match self.peek()? {
                b',' => {
                    self.pos += 1;
                    self.skip_ws();
                }
                b'}' => {
                    self.pos += 1;
                    return Some(());
                }
                _ => return None,
            }
        }
    }

    fn skip_value(&mut self, depth: usize) -> Option<()> {
        if depth > MAX_JSON_DEPTH {
            return None;
        }
        self.skip_ws();
        match self.peek()? {
            b'"' => self.parse_string().map(|_| ()),
            b'{' => self.skip_object(depth),
            b'[' => self.skip_array(depth),
            b't' => self.skip_literal(b"true"),
            b'f' => self.skip_literal(b"false"),
            b'n' => self.skip_literal(b"null"),
            _ => self.skip_number(),
        }
    }

    fn parse_files_array(&mut self) -> Option<Vec<String>> {
        self.take_byte(b'[')?;
        self.skip_ws();
        let mut entries = Vec::new();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Some(entries);
        }
        loop {
            self.skip_ws();
            if self.peek() == Some(b'"') {
                entries.push(self.parse_string()?);
            } else {
                self.skip_value(1)?;
            }
            self.skip_ws();
            match self.peek()? {
                b',' => self.pos += 1,
                b']' => {
                    self.pos += 1;
                    return Some(entries);
                }
                _ => return None,
            }
        }
    }
    fn parse_bin_object(&mut self) -> Option<Vec<String>> {
        self.take_byte(b'{')?;
        self.skip_ws();
        let mut targets = Vec::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Some(targets);
        }
        loop {
            let _ = self.parse_string()?;
            self.skip_ws();
            self.take_byte(b':')?;
            self.skip_ws();
            if self.peek() == Some(b'"') {
                targets.push(self.parse_string()?);
            } else {
                self.skip_value(2)?;
            }
            self.skip_ws();
            match self.peek()? {
                b',' => {
                    self.pos += 1;
                    self.skip_ws();
                }
                b'}' => {
                    self.pos += 1;
                    return Some(targets);
                }
                _ => return None,
            }
        }
    }
    fn parse_root_field(
        &mut self,
        key: &str,
        files: &mut Option<Vec<String>>,
        main: &mut Option<String>,
        bins: &mut Vec<String>,
    ) -> Option<()> {
        match (key, self.peek()) {
            ("files", Some(b'[')) => *files = Some(self.parse_files_array()?),
            ("main", Some(b'"')) => *main = Some(self.parse_string()?),
            ("bin", Some(b'"')) => *bins = vec![self.parse_string()?],
            ("bin", Some(b'{')) => *bins = self.parse_bin_object()?,
            _ => {
                match key {
                    "files" => *files = None,
                    "main" => *main = None,
                    "bin" => bins.clear(),
                    _ => {}
                }
                self.skip_value(1)?;
            }
        }
        Some(())
    }
}

/// Extract top-level `files` array and mandatory `main`/`bin` path targets from `package.json`.
pub(crate) fn extract_package_json_fields(text: &str) -> Option<(Vec<String>, Vec<String>)> {
    let mut scanner = JsonScanner::new(text);
    scanner.skip_ws();
    scanner.take_byte(b'{')?;
    scanner.skip_ws();

    let mut files: Option<Vec<String>> = None;
    let mut main: Option<String> = None;
    let mut bins: Vec<String> = Vec::new();
    if scanner.peek() == Some(b'}') {
        scanner.pos += 1;
    } else {
        loop {
            let key = scanner.parse_string()?;
            scanner.skip_ws();
            scanner.take_byte(b':')?;
            scanner.skip_ws();
            scanner.parse_root_field(&key, &mut files, &mut main, &mut bins)?;
            scanner.skip_ws();
            match scanner.peek()? {
                b',' => {
                    scanner.pos += 1;
                    scanner.skip_ws();
                }
                b'}' => {
                    scanner.pos += 1;
                    break;
                }
                _ => return None,
            }
        }
    }
    scanner.skip_ws();
    if scanner.pos != scanner.bytes.len() {
        return None;
    }
    let mut always_entries = Vec::with_capacity(bins.len() + usize::from(main.is_some()));
    if let Some(m) = main {
        always_entries.push(m);
    }
    always_entries.extend(bins);
    Some((files?, always_entries))
}
