//! `cargo-fuzz` target for `-P`/`-I` glob patterns, `.dockerignore`, `package.json`, and archive prechecks (#789).

#![no_main]
#![forbid(unsafe_code)]

use _rust_ext::fuzz_entrypoints::{fuzz_patterns_and_ignore_bytes, fuzz_zip_precheck_bytes};
use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    let _ = fuzz_patterns_and_ignore_bytes(data);
    assert!(fuzz_zip_precheck_bytes(data));
});
