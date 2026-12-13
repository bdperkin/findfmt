//! MIME lookup, `splitext`, and URL-scheme resolution mirroring Python's `mimetypes` (#583).

use std::borrow::Cow;

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyTuple};

/// Live view of Python's `mimetypes._db` dictionaries refreshed per classification operation.
pub struct LiveMimeDb<'py> {
    guess_type_fn: Bound<'py, PyAny>,
    strict_dict: Bound<'py, PyDict>,
    suffix_map: Bound<'py, PyDict>,
    encodings_map: Bound<'py, PyDict>,
}

impl<'py> LiveMimeDb<'py> {
    /// Read the active `mimetypes._db` dictionaries so runtime `mimetypes.add_type` calls take effect.
    ///
    /// # Errors
    ///
    /// Returns a [`PyErr`] if importing or inspecting Python's `mimetypes` module fails.
    pub fn from_python(py: Python<'py>) -> PyResult<Self> {
        let mime_mod = py.import("mimetypes")?;
        if mime_mod.getattr("_db")?.is_none() {
            mime_mod.call_method0("init")?;
        }
        let db = mime_mod.getattr("_db")?;
        let types_map_tuple = db.getattr("types_map")?.cast_into::<PyTuple>()?;
        Ok(Self {
            guess_type_fn: mime_mod.getattr("guess_type")?,
            strict_dict: types_map_tuple.get_item(1)?.cast_into::<PyDict>()?,
            suffix_map: db.getattr("suffix_map")?.cast_into::<PyDict>()?,
            encodings_map: db.getattr("encodings_map")?.cast_into::<PyDict>()?,
        })
    }

    /// Match `mimetypes.guess_type(str_path)[0]` against the live Python `mimetypes` engine.
    #[must_use]
    pub fn guess_mime_type(&self, str_path: &str) -> Option<String> {
        if should_delegate_colon_to_python(str_path) {
            return self
                .guess_type_fn
                .call1((str_path,))
                .ok()
                .and_then(|res| res.get_item(0).ok())
                .and_then(|item| item.extract::<Option<String>>().ok())
                .flatten();
        }
        let dict_str = |d: &Bound<'py, PyDict>, key: &str| -> Option<String> {
            d.get_item(key)
                .ok()
                .flatten()
                .and_then(|v| v.extract().ok())
        };
        guess_file_mime_with_lookup(
            str_path,
            false,
            |k| dict_str(&self.suffix_map, k),
            |k| self.encodings_map.contains(k).unwrap_or(false),
            |k| dict_str(&self.strict_dict, k),
        )
    }
}

/// Split `(root, ext)` matching Python's `os.path.splitext` leading-dot semantics.
#[must_use]
pub fn py_splitext(path: &str) -> (String, String) {
    py_splitext_mode(path, false)
}

/// Extract the trailing file extension (without `'.'`) while ignoring leading-dot stems (#810).
#[must_use]
pub fn trailing_extension(path: &str) -> Option<&str> {
    #[cfg(windows)]
    let sep_idx = path.rfind(['/', '\\']);
    #[cfg(not(windows))]
    let sep_idx = path.rfind('/');
    let filename = sep_idx.map_or(path, |i| &path[i + 1..]);
    let non_dot = filename.bytes().position(|b| b != b'.')?;
    let after_leading_dots = &filename[non_dot..];
    let dot_rel = after_leading_dots.rfind('.')?;
    let ext = &after_leading_dots[dot_rel + 1..];
    (!ext.is_empty()).then_some(ext)
}

/// Look up a deterministic compile-time MIME type via `mime_guess` with zero I/O (#810).
#[must_use]
pub fn guess_static_mime_type(path: &str) -> Option<&'static str> {
    trailing_extension(path).and_then(|ext| mime_guess::from_ext(ext).first_raw())
}

/// Zero-allocation slice version of [`py_splitext`] matching `os.path.splitext` leading-dot semantics.
#[must_use]
pub(crate) fn py_splitext_slice(path: &str, posix_only: bool) -> (&str, &str) {
    #[cfg(windows)]
    let sep_idx = if posix_only {
        path.rfind('/')
    } else {
        path.rfind(['/', '\\'])
    };
    #[cfg(not(windows))]
    let sep_idx = {
        let _ = posix_only;
        path.rfind('/')
    };
    let name_start = sep_idx.map_or(0, |i| i + 1);
    let filename = &path[name_start..];
    let Some(non_dot_rel) = filename.bytes().position(|b| b != b'.') else {
        return (path, "");
    };
    let search_start = name_start + non_dot_rel;
    match path[search_start..].rfind('.') {
        Some(dot_rel) => {
            let dot_idx = search_start + dot_rel;
            (&path[..dot_idx], &path[dot_idx..])
        }
        None => (path, ""),
    }
}

pub(crate) fn py_splitext_mode(path: &str, posix_only: bool) -> (String, String) {
    let (root, ext) = py_splitext_slice(path, posix_only);
    (root.to_owned(), ext.to_owned())
}

#[inline]
pub(crate) fn lowercase_cow(s: &str) -> Cow<'_, str> {
    if s.bytes().all(|b| b.is_ascii() && !b.is_ascii_uppercase()) {
        Cow::Borrowed(s)
    } else {
        Cow::Owned(s.to_lowercase())
    }
}

#[cfg(windows)]
fn should_delegate_colon_to_python(str_path: &str) -> bool {
    if !str_path.contains(':') {
        return false;
    }
    let bytes = str_path.as_bytes();
    !(bytes.len() >= 2
        && bytes[0].is_ascii_alphabetic()
        && bytes[1] == b':'
        && !str_path[2..].contains(':'))
}

#[cfg(not(windows))]
fn should_delegate_colon_to_python(str_path: &str) -> bool {
    str_path.contains(':')
}

fn has_url_scheme(str_path: &str) -> bool {
    if let Some(colon_idx) = str_path.find(':')
        && colon_idx > 1
    {
        let scheme = &str_path[..colon_idx];
        return scheme
            .as_bytes()
            .first()
            .is_some_and(u8::is_ascii_alphabetic)
            && scheme
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'+' | b'-' | b'.'));
    }
    false
}

fn scheme_uses_params(scheme_lower: &str) -> bool {
    scheme_lower.strip_prefix('s') == Some("http")
        || matches!(
            scheme_lower,
            "" | "ftp"
                | "hdl"
                | "prospero"
                | "http"
                | "imap"
                | "https"
                | "rtsp"
                | "rtsps"
                | "rtspu"
                | "sip"
                | "sips"
                | "mms"
                | "sftp"
                | "tel"
        )
}

enum MimeUrlOutcome<'a> {
    DirectMime(Option<String>),
    FilePath { path: &'a str, posix_only: bool },
}

fn parse_mime_url_or_path(str_path: &str) -> MimeUrlOutcome<'_> {
    let trimmed = str_path.trim_matches(|c: char| c <= ' ');
    if has_url_scheme(trimmed)
        && let Some(colon_idx) = trimmed.find(':')
    {
        let scheme_lower = trimmed[..colon_idx].to_ascii_lowercase();
        let rest = &trimmed[colon_idx + 1..];
        let end = rest.find(['?', '#']).unwrap_or(rest.len());
        let mut path_part = match rest[..end].strip_prefix("//") {
            Some(after_slashes) => match after_slashes.find('/') {
                Some(slash_idx) => &after_slashes[slash_idx..],
                None => "",
            },
            None => &rest[..end],
        };
        if scheme_lower == "data" {
            let Some(comma_idx) = path_part.find(',') else {
                return MimeUrlOutcome::DirectMime(None);
            };
            let before_comma = &path_part[..comma_idx];
            let raw_type = match before_comma.find(';') {
                Some(semi_idx) => &before_comma[..semi_idx],
                None => before_comma,
            };
            let mime = if raw_type.contains('=') || !raw_type.contains('/') {
                "text/plain".to_owned()
            } else {
                raw_type.to_owned()
            };
            return MimeUrlOutcome::DirectMime(Some(mime));
        }
        if scheme_uses_params(&scheme_lower) {
            let last_seg_start = path_part.rfind('/').map_or(0, |idx| idx + 1);
            if let Some(semi_rel) = path_part[last_seg_start..].find(';') {
                path_part = &path_part[..last_seg_start + semi_rel];
            }
        }
        return MimeUrlOutcome::FilePath {
            path: path_part,
            posix_only: true,
        };
    }
    MimeUrlOutcome::FilePath {
        path: str_path,
        posix_only: false,
    }
}

pub(crate) fn guess_mime_with_lookup<FSuf, FEnc, FType>(
    str_path: &str,
    lookup_suffix: FSuf,
    has_encoding: FEnc,
    lookup_type: FType,
) -> Option<String>
where
    FSuf: Fn(&str) -> Option<String>,
    FEnc: Fn(&str) -> bool,
    FType: Fn(&str) -> Option<String>,
{
    match parse_mime_url_or_path(str_path) {
        MimeUrlOutcome::DirectMime(mime) => mime,
        MimeUrlOutcome::FilePath { path, posix_only } => {
            guess_file_mime_with_lookup(path, posix_only, lookup_suffix, has_encoding, lookup_type)
        }
    }
}

fn guess_file_mime_with_lookup<FSuf, FEnc, FType>(
    target: &str,
    posix_only: bool,
    lookup_suffix: FSuf,
    has_encoding: FEnc,
    lookup_type: FType,
) -> Option<String>
where
    FSuf: Fn(&str) -> Option<String>,
    FEnc: Fn(&str) -> bool,
    FType: Fn(&str) -> Option<String>,
{
    let (base_slice, ext_slice) = py_splitext_slice(target, posix_only);
    let first_lower = lowercase_cow(ext_slice);
    let Some(first_mapped) = lookup_suffix(&first_lower) else {
        if has_encoding(ext_slice) {
            let (_, ne) = py_splitext_slice(base_slice, posix_only);
            return lookup_type(&lowercase_cow(ne));
        }
        return lookup_type(&first_lower);
    };

    let mut combined = format!("{base_slice}{first_mapped}");
    let (mut base, mut ext) = py_splitext_mode(&combined, posix_only);
    for _ in 1..8 {
        let lower = lowercase_cow(&ext);
        let Some(mapped) = lookup_suffix(&lower) else {
            break;
        };
        combined.clear();
        combined.push_str(&base);
        combined.push_str(&mapped);
        let (nb, ne) = py_splitext_mode(&combined, posix_only);
        base = nb;
        ext = ne;
    }
    if has_encoding(&ext) {
        let (_, ne) = py_splitext_slice(&base, posix_only);
        return lookup_type(&lowercase_cow(ne));
    }
    lookup_type(&lowercase_cow(&ext))
}

#[cfg(test)]
#[path = "mime_guess_tests.rs"]
mod tests;
