//! `FreeDesktop` `shared-mime-info` binary `magic`, `aliases`, and `subclasses` parser (#813).

use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::env;
use std::ffi::{OsStr, OsString};
use std::fs;
use std::path::{Path, PathBuf};

const MAGIC_HEADER: &[u8] = b"MIME-Magic\0\n";
const MAX_MIME_DB_FILE_BYTES: usize = 16 * 1024 * 1024;

#[derive(Clone, Debug)]
pub(crate) struct MimeHierarchyDb {
    pub(crate) first_magic_path: PathBuf,
    aliases: BTreeMap<String, String>,
    parents: BTreeMap<String, Vec<String>>,
}

impl MimeHierarchyDb {
    pub(crate) fn canonical_mime<'a>(&'a self, mime: &'a str) -> &'a str {
        let trimmed = mime.trim();
        self.aliases.get(trimmed).map_or(trimmed, String::as_str)
    }

    fn direct_parents_of(&self, current: &str) -> Vec<String> {
        let mut list = self.parents.get(current).cloned().unwrap_or_default();
        if current.starts_with("text/")
            && current != "text/plain"
            && !list.iter().any(|p| p == "text/plain")
        {
            list.push("text/plain".to_owned());
        }
        list
    }

    pub(crate) fn ancestors_of(&self, mime: &str) -> Vec<String> {
        let start = self.canonical_mime(mime).to_owned();
        let mut visited = BTreeSet::from([start.clone()]);
        let mut queue = VecDeque::from([start]);
        let mut ordered = Vec::new();

        while let Some(current) = queue.pop_front() {
            for parent in self.direct_parents_of(&current) {
                if !visited.insert(parent.clone()) {
                    continue;
                }
                if !matches!(
                    parent.as_str(),
                    "all/all" | "all/allfiles" | "application/octet-stream"
                ) {
                    ordered.push(parent.clone());
                }
                queue.push_back(parent);
            }
        }
        ordered
    }
}

pub(crate) fn resolve_mime_dirs_from_vars(
    tree_magic_dir: Option<&OsStr>,
    xdg_data_dirs: Option<&OsStr>,
    xdg_data_home: Option<&OsStr>,
    home: Option<&OsStr>,
) -> Vec<PathBuf> {
    if let Some(explicit) = tree_magic_dir {
        return vec![PathBuf::from(explicit)];
    }

    let mut dirs = Vec::new();
    let data_dirs = match xdg_data_dirs {
        Some(val) if !val.is_empty() => val.to_os_string(),
        _ => OsString::from("/usr/local/share/:/usr/share/"),
    };
    dirs.extend(env::split_paths(&data_dirs).map(|base| base.join("mime")));

    let resolved_home = match xdg_data_home {
        Some(val) if !val.is_empty() => Some(PathBuf::from(val)),
        _ => home.map(|h| Path::new(h).join(".local/share")),
    };
    if let Some(dh) = resolved_home {
        dirs.push(dh.join("mime"));
    }

    #[cfg(target_os = "macos")]
    dirs.push(Path::new("/opt/homebrew/share/mime").to_path_buf());

    dirs
}

fn split_digits_u32(input: &[u8], default: u32) -> (u32, &[u8]) {
    let count = input.iter().take_while(|b| b.is_ascii_digit()).count();
    let parsed = std::str::from_utf8(&input[..count])
        .ok()
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(default);
    (parsed, &input[count..])
}

fn consume_optional_rule_tail(mut input: &[u8], val_len: usize) -> Option<(&[u8], u32)> {
    if let Some(after_amp) = input.strip_prefix(b"&") {
        input = after_amp.get(val_len..)?;
    }
    if let Some(after_tilde) = input.strip_prefix(b"~") {
        let (_, rest) = split_digits_u32(after_tilde, 1);
        input = rest;
    }
    let mut region_len = 0_u32;
    if let Some(after_plus) = input.strip_prefix(b"+") {
        let (parsed, rest) = split_digits_u32(after_plus, 0);
        region_len = parsed;
        input = rest;
    }
    Some((input.strip_prefix(b"\n")?, region_len))
}

fn consume_magic_rule(input: &[u8]) -> Option<&[u8]> {
    let (_, after_indent) = split_digits_u32(input, 0);
    let after_gt = after_indent.strip_prefix(b">")?;
    let (start_off, after_off) = split_digits_u32(after_gt, 0);
    let after_eq = after_off.strip_prefix(b"=")?;
    let (&len_hi, rest_len) = after_eq.split_first()?;
    let (&len_lo, after_len) = rest_len.split_first()?;
    let val_len = usize::from(u16::from_be_bytes([len_hi, len_lo]));
    if val_len == 0 {
        return None;
    }
    let after_val = after_len.get(val_len..)?;
    let (rest, region_len) = consume_optional_rule_tail(after_val, val_len)?;
    let _ = (start_off as usize)
        .checked_add(val_len)?
        .checked_add(region_len as usize)?;
    Some(rest)
}

fn consume_section_header(input: &[u8]) -> Option<&[u8]> {
    let after_open = input.strip_prefix(b"[")?;
    let nl_pos = after_open.iter().position(|&b| b == b'\n')?;
    let header_line = after_open[..nl_pos].strip_suffix(b"]")?;
    let colon_pos = header_line.iter().position(|&b| b == b':')?;
    let mime_bytes = &header_line[colon_pos + 1..];
    if colon_pos == 0 || mime_bytes.is_empty() {
        return None;
    }
    let _ = std::str::from_utf8(mime_bytes).ok()?;
    Some(&after_open[nl_pos + 1..])
}

pub(crate) fn parse_magic_rule_count(bytes: &[u8]) -> Option<usize> {
    let mut rest = bytes.strip_prefix(MAGIC_HEADER)?;
    let mut rule_count = 0_usize;
    while !rest.is_empty() {
        rest = consume_section_header(rest)?;
        while !rest.is_empty() && !rest.starts_with(b"[") {
            rest = consume_magic_rule(rest)?;
            rule_count = rule_count.saturating_add(1);
        }
    }
    Some(rule_count)
}

pub(crate) fn parse_two_column_lines(contents: &str) -> Option<Vec<(String, String)>> {
    let mut pairs = Vec::new();
    for line in contents.lines().filter(|l| !l.is_empty()) {
        let mut parts = line.split_whitespace();
        let first = parts.next()?;
        let second = parts.next()?;
        pairs.push((first.to_owned(), second.to_owned()));
    }
    Some(pairs)
}

enum DbFileRead {
    Missing,
    Invalid,
    Bytes(Vec<u8>),
}

fn read_db_regular_file(path: &Path) -> DbFileRead {
    if fs::symlink_metadata(path).is_err() {
        return DbFileRead::Missing;
    }
    match crate::header::read_header_nonblocking(path, MAX_MIME_DB_FILE_BYTES) {
        Some(insp)
            if insp
                .opened_meta
                .as_ref()
                .is_some_and(|m| m.file_type().is_file()) =>
        {
            DbFileRead::Bytes(insp.buffer)
        }
        _ => DbFileRead::Invalid,
    }
}

fn read_db_two_columns(path: &Path) -> Option<Vec<(String, String)>> {
    match read_db_regular_file(path) {
        DbFileRead::Missing => Some(Vec::new()),
        DbFileRead::Invalid => None,
        DbFileRead::Bytes(bytes) => std::str::from_utf8(&bytes)
            .ok()
            .and_then(parse_two_column_lines),
    }
}

fn visit_cycle_dfs(start: &str, db: &MimeHierarchyDb, states: &mut BTreeMap<String, u8>) -> bool {
    if states.get(start).copied() == Some(2) {
        return false;
    }
    let mut stack: Vec<(String, Vec<String>, usize)> =
        vec![(start.to_owned(), db.direct_parents_of(start), 0)];
    states.insert(start.to_owned(), 1);
    while let Some((node, parents, idx)) = stack.last_mut() {
        if *idx >= parents.len() {
            let finished = node.clone();
            stack.pop();
            states.insert(finished, 2);
            continue;
        }
        let parent = parents[*idx].clone();
        *idx += 1;
        match states.get(&parent).copied() {
            Some(1) => return true,
            Some(2) => {}
            _ => {
                states.insert(parent.clone(), 1);
                let next_parents = db.direct_parents_of(&parent);
                stack.push((parent, next_parents, 0));
            }
        }
    }
    false
}

fn has_subclass_cycle(db: &MimeHierarchyDb) -> bool {
    let mut states: BTreeMap<String, u8> = BTreeMap::new();
    db.parents
        .keys()
        .any(|child| visit_cycle_dfs(child, db, &mut states))
}

pub(crate) fn load_hierarchy_from_dirs(dirs: &[PathBuf]) -> Option<MimeHierarchyDb> {
    let mut first_magic: Option<PathBuf> = None;
    let mut total_rules = 0_usize;
    for dir in dirs {
        let candidate = dir.join("magic");
        match read_db_regular_file(&candidate) {
            DbFileRead::Missing => {}
            DbFileRead::Invalid => return None,
            DbFileRead::Bytes(bytes) => {
                let count = parse_magic_rule_count(&bytes)?;
                total_rules = total_rules.saturating_add(count);
                if count > 0 && first_magic.is_none() {
                    first_magic = Some(candidate);
                }
            }
        }
    }
    if total_rules == 0 {
        return None;
    }
    let first_magic_path = first_magic?;

    let mut aliases = BTreeMap::new();
    for dir in dirs {
        for (alias, target) in read_db_two_columns(&dir.join("aliases"))? {
            aliases.insert(alias, target);
        }
    }

    let mut parents: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for dir in dirs {
        for (raw_child, raw_parent) in read_db_two_columns(&dir.join("subclasses"))? {
            let child = aliases.get(&raw_child).cloned().unwrap_or(raw_child);
            let parent = aliases.get(&raw_parent).cloned().unwrap_or(raw_parent);
            let entry = parents.entry(child).or_default();
            if !entry.contains(&parent) {
                entry.push(parent);
            }
        }
    }

    let db = MimeHierarchyDb {
        first_magic_path,
        aliases,
        parents,
    };
    if has_subclass_cycle(&db) {
        return None;
    }
    Some(db)
}
