//! Minimal strict RFC 8259 JSON parser for `package.json` `files` and `main` fields (#111).

use std::collections::HashMap;

use crate::npm_json_str::parse_json_string;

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

    fn parse_string(&mut self) -> Option<String> {
        parse_json_string(self.bytes, &mut self.pos)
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
                self.skip_value(2)?;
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
        let mut entries: HashMap<String, Option<String>> = HashMap::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Some(Vec::new());
        }
        loop {
            let key = self.parse_string()?;
            self.skip_ws();
            self.take_byte(b':')?;
            self.skip_ws();
            if self.peek() == Some(b'"') {
                entries.insert(key, Some(self.parse_string()?));
            } else {
                entries.insert(key, None);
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
                    return Some(entries.into_values().flatten().collect());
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
