//! Unit tests for `findfmt_rs::npm_json` and `findfmt_rs::npm_files` (#111).

use std::fs;
use std::path::Path;

use super::*;

#[test]
fn package_json_valid_escapes_nested_values_and_overwrites() {
    let root = Path::new("/pkg");
    let json = r#"{
        "name": "demo-\"\\\/\b\f\n\r\t\u0041\u006a\uD83D\uDE00",
        "version": 1,
        "zero": 0,
        "neg": -12.34e+5,
        "exp": 9E-2,
        "flag_t": true,
        "flag_f": false,
        "empty_val": null,
        "empty_obj": {},
        "empty_arr": [],
        "nested": {"a": [1, {"b": true, "c": 2}]},
        "files": "overwritten_by_array",
        "main": 123,
        "bin": 456,
        "bin": "./cli/old.js",
        "bin": {"app": "./bin/sub/app.js", "ignored": 99, "dup": "./bin/sub/app.js"},
        "files": [
            "{dist,extra}/",
            "!dist/*.map",
            "src/{a,{b,c}}.js",
            "\\{lit,ok\\}.txt",
            "{1,2}{3,4}{5,6}{7,8}{9,0}{a,b}{c,d}",
            42,
            null,
            " ",
            "!",
            "./lib/sub/file.js",
            "[z-a]"
        ],
        "main": "./entry/sub/index.js"
    }"#;
    let matcher = PackageJsonFilesMatcher::from_text(root, json).expect_npm();

    assert_eq!(matcher.check_scoped(root, true), None);
    assert_eq!(matcher.check_scoped(Path::new("/other/a.js"), false), None);

    for (rel, is_dir, expected) in [
        ("package.json", false, Some(false)),
        ("README", false, Some(false)),
        ("readme.md", false, Some(false)),
        ("LICENSE", false, Some(false)),
        ("LICENCE", false, Some(false)),
        ("license.txt", false, Some(false)),
        ("Licence.MIT", false, Some(false)),
        ("other/README.md", false, Some(true)),
        ("entry", true, Some(false)),
        ("entry/sub", true, Some(false)),
        ("entry/sub/index.js", false, Some(false)),
        ("entry/sub/other.js", false, Some(true)),
        ("bin", true, Some(false)),
        ("bin/sub", true, Some(false)),
        ("bin/sub/app.js", false, Some(false)),
        ("bin/sub/other.js", false, Some(true)),
        ("dist", true, Some(false)),
        ("dist/app.js", false, Some(false)),
        ("dist/app.js.map", false, Some(true)),
        ("extra/mod.js", false, Some(false)),
        ("src", true, Some(false)),
        ("src/a.js", false, Some(false)),
        ("src/c.js", false, Some(false)),
        ("src/d.js", false, Some(true)),
        ("{lit,ok}.txt", false, Some(false)),
        ("lib", true, Some(false)),
        ("lib/sub", true, Some(false)),
        ("docs", true, Some(true)),
    ] {
        assert_eq!(
            matcher.check_scoped(&root.join(rel), is_dir),
            expected,
            "mismatch for {rel} (is_dir={is_dir})"
        );
    }
}

#[test]
fn package_json_empty_files_main_escape_and_descendant_reinclude() {
    let root = Path::new("/pkg");
    let empty_files = PackageJsonFilesMatcher::from_text(
        root,
        r#"{"files": [], "main": "../outside.js", "bin": {}}"#,
    )
    .expect_npm();
    assert_eq!(
        empty_files.check_scoped(&root.join("package.json"), false),
        Some(false)
    );
    assert_eq!(
        empty_files.check_scoped(&root.join("index.js"), false),
        Some(true)
    );

    let root_dot = PackageJsonFilesMatcher::from_text(
        root,
        r#"{"files": ["./", "!secret.txt"], "bin": "./cli/run.js"}"#,
    )
    .expect_npm();
    assert_eq!(
        root_dot.check_scoped(&root.join("any/file.js"), false),
        Some(false)
    );
    assert_eq!(
        root_dot.check_scoped(&root.join("secret.txt"), false),
        Some(true)
    );
    assert_eq!(
        root_dot.check_scoped(&root.join("cli/run.js"), false),
        Some(false)
    );

    let dotdot_main = PackageJsonFilesMatcher::from_text(
        root,
        r#"{"files": ["src/", "!src/priv/", "src/priv/ok.js", "a\\,b"], "main": "..", "bin": "./"}"#,
    )
    .expect_npm();
    assert_eq!(
        dotdot_main.check_scoped(&root.join("src/priv"), true),
        Some(false)
    );
    assert_eq!(
        dotdot_main.check_scoped(&root.join("src/priv/ok.js"), false),
        Some(false)
    );
    assert_eq!(
        dotdot_main.check_scoped(&root.join("src/priv/no.js"), false),
        Some(true)
    );
    assert_eq!(
        dotdot_main.check_scoped(&root.join("a,b"), false),
        Some(false)
    );
    let esc_inside_brace =
        PackageJsonFilesMatcher::from_text(root, r#"{"files": ["{a\\,b,c}.js"]}"#).expect_npm();
    assert_eq!(
        esc_inside_brace.check_scoped(&root.join("a,b.js"), false),
        Some(false)
    );
    assert_eq!(
        esc_inside_brace.check_scoped(&root.join("c.js"), false),
        Some(false)
    );

    // [N4] Duplicate "bin" keys use last-key-wins overwrite (string or non-string)
    let dup_bin = PackageJsonFilesMatcher::from_text(
        root,
        r#"{"files": [], "bin": {"cli": "bin/old.js", "cli": "bin/new.js", "drop": "bin/x.js", "drop": 123}}"#,
    )
    .expect_npm();
    assert_eq!(
        dup_bin.check_scoped(&root.join("bin/old.js"), false),
        Some(true)
    );
    assert_eq!(
        dup_bin.check_scoped(&root.join("bin/new.js"), false),
        Some(false)
    );
    assert_eq!(
        dup_bin.check_scoped(&root.join("bin/x.js"), false),
        Some(true)
    );
}

#[test]
fn package_json_rejects_malformed_json_and_missing_files_key() {
    let root = Path::new("/pkg");
    let deep = format!("{}{}{}", "[".repeat(70), "0", "]".repeat(70));
    let deep_obj = format!("{{\"deep\": {deep}, \"files\": []}}");

    for invalid in [
        "",
        "[]",
        "{}",
        r#"{"name": "no-files"}"#,
        r#"{"files": [], "files": "not-array", "main": "a.js", "main": 0}"#,
        r#"{"files": []} trailing"#,
        r#"{"files": [1 2]}"#,
        r#"{"files": ["unterminated"#,
        r#"{"files": ["bad\xescape"]}"#,
        "{\"files\": [\"ctrl\x01char\"]}",
        r#"{"files": ["\u123g"]}"#,
        r#"{"files": ["\uD800\u0041"]}"#,
        r#"{"files": ["\uD800"]}"#,
        r#"{"files": [trux]}"#,
        r#"{"files": [-x]}"#,
        r#"{"files": [1.]}"#,
        r#"{"files": [1e]}"#,
        r#"{"a": [1 2], "files": []}"#,
        r#"{"a": {"k": 1 "m": 2}, "files": []}"#,
        r#"{"bin": {"k": "a" "m": "b"}, "files": []}"#,
        r#"{"a": 1 "files": []}"#,
        &deep_obj,
    ] {
        assert!(
            PackageJsonFilesMatcher::from_text(root, invalid).is_none(),
            "expected None for: {invalid}"
        );
    }
}

#[test]
fn package_json_spec_file_loading() -> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_npm_pkg_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp)?;

    assert!(PackageJsonFilesMatcher::from_spec_file(&tmp, &tmp.join("package.json")).is_none());
    assert!(PackageJsonFilesMatcher::from_spec_file(&tmp, &tmp).is_none());

    let pkg = tmp.join("package.json");
    fs::write(&pkg, r#"{"files": ["dist/"]}"#)?;
    let matcher = PackageJsonFilesMatcher::from_spec_file(&tmp, &pkg).expect_npm();
    assert_eq!(
        matcher.check_scoped(&tmp.join("dist/index.js"), false),
        Some(false)
    );
    assert_eq!(
        matcher.check_scoped(&tmp.join("src/index.js"), false),
        Some(true)
    );

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

trait ExpectNpm<T> {
    fn expect_npm(self) -> T;
}

impl<T> ExpectNpm<T> for Option<T> {
    fn expect_npm(self) -> T {
        match self {
            Some(v) => v,
            None => panic!("expected Some(PackageJsonFilesMatcher) in unit test"),
        }
    }
}
