//! Unit tests for `findfmt_rs::dockerignore` and `dockerignore_nfa` (`#446`, `#843`).

use std::fs;
use std::path::Path;

use super::*;

#[test]
fn dockerignore_parsing_cleaning_comments_and_bom() {
    let root = Path::new("/ctx");
    assert!(
        DockerignoreMatcher::from_text(root, "\u{feff}# comment\n   \n.\n/\n!\n!/\n").is_none()
    );

    let text = "\u{feff}# col0 comment\r\n  #literal_hash\r\n///a//b/./c/../d/\n/../abs_pop\n../rel_up\na/..\n";
    let matcher = DockerignoreMatcher::from_text(root, text).expect_test();
    assert_eq!(
        matcher.check_scoped(&root.join("#literal_hash"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("a/b/d"), false), Some(true));
    assert_eq!(
        matcher.check_scoped(&root.join("./a/b/d"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("abs_pop"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("a"), true), None);
    assert_eq!(matcher.check_scoped(root, true), None);
    assert_eq!(matcher.check_scoped(Path::new("/other/file"), false), None);
    assert_eq!(
        matcher.check_scoped(&root.join("a").join("..").join("b"), false),
        None
    );
}

#[test]
fn dockerignore_char_classes_escapes_and_malformed_lines() {
    let root = Path::new("/ctx");
    let rules = "\
file[0-9].txt
[^a-z].log
esc\\*\\?\\[\\].dat
[\\--\\]].sym
[z-a].bad
unclosed[abc
empty[]
negempty[^]
bad_esc[\\
bad_range_end[a-]
bad_range_esc[a-\\
trailing_slash\\
a\\**/b
";
    let matcher = DockerignoreMatcher::from_text(root, rules).expect_test();
    assert_eq!(
        matcher.check_scoped(&root.join("file5.txt"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("filex.txt"), false), None);
    assert_eq!(matcher.check_scoped(&root.join("9.log"), false), Some(true));
    assert_eq!(matcher.check_scoped(&root.join("a.log"), false), None);
    // Negated class must never match '/'
    assert_eq!(matcher.check_scoped(&root.join("dir/.log"), false), None);
    assert_eq!(
        matcher.check_scoped(&root.join("esc*?[]").with_extension("dat"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("-.sym"), false), Some(true));
    assert_eq!(matcher.check_scoped(&root.join("].sym"), false), Some(true));
    assert_eq!(matcher.check_scoped(&root.join("a*/b"), false), Some(true));
}

#[test]
fn dockerignore_doublestar_variants() {
    let root = Path::new("/ctx");
    let rules = "\
**/*.tmp
src/**/**/gen/*.o
vendor/**
a**/*.txt
mid**end.dat
**tail.bin
";
    let matcher = DockerignoreMatcher::from_text(root, rules).expect_test();
    assert_eq!(
        matcher.check_scoped(&root.join("root.tmp"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("x/y/deep.tmp"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("src/gen/a.o"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("src/k/m/gen/a.o"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("vendor/pkg/a.go"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("vendor"), true), None);
    assert_eq!(matcher.check_scoped(&root.join("a.txt"), false), Some(true));
    assert_eq!(matcher.check_scoped(&root.join("b.txt"), false), None);
    assert_eq!(
        matcher.check_scoped(&root.join("a/foo.txt"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("abc/x/y/foo.txt"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("mid_1/2_end.dat"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("sub/xxtail.bin"), false),
        Some(true)
    );
}

#[test]
fn dockerignore_dotall_newlines_and_standalone_doublestar() {
    let root = Path::new("/ctx");
    let star_all = DockerignoreMatcher::from_text(root, "**\n").expect_test();
    assert_eq!(
        star_all.check_scoped(&root.join("a\nb.txt"), false),
        Some(true)
    );

    let nl = DockerignoreMatcher::from_text(root, "a?b\nc*d\n").expect_test();
    assert_eq!(nl.check_scoped(&root.join("a\nb"), false), Some(true));
    assert_eq!(nl.check_scoped(&root.join("c\n\nd"), false), Some(true));
}

#[test]
fn dockerignore_negation_parent_matching_and_descendant_pruning() {
    let root = Path::new("/ctx");
    let rules = "\
*
!src/app.py
!a**/keep.txt
!**/global.keep
!***b/zero.txt
!a\\**/esc_keep.txt
";
    let matcher = DockerignoreMatcher::from_text(root, rules).expect_test();
    assert_eq!(
        matcher.check_scoped(&root.join("README.md"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("src"), true), Some(false));
    assert_eq!(
        matcher.check_scoped(&root.join("src/app.py"), false),
        Some(false)
    );
    assert_eq!(
        matcher.check_scoped(&root.join("src/other.py"), false),
        Some(true)
    );
    assert_eq!(matcher.check_scoped(&root.join("alpha"), true), Some(false));
    assert_eq!(
        matcher.check_scoped(&root.join("alpha/sub/keep.txt"), false),
        Some(false)
    );
    // Unrelated dir still pruned unless global ** negation reaches it
    assert_eq!(matcher.check_scoped(&root.join("zzz"), true), Some(false));

    // Tight negation without global **: ***b matches any prefix at 0 chars (prefix_only=true)
    let tight = DockerignoreMatcher::from_text(root, "*\n!***b/z.txt\n").expect_test();
    assert_eq!(tight.check_scoped(&root.join("other"), true), Some(false));

    // Exact mismatch, depth exhaustion, & prefix mismatch prune directory
    let exact_only =
        DockerignoreMatcher::from_text(root, "*\n!src/app.py\n!pre**/x.txt\n").expect_test();
    assert_eq!(
        exact_only.check_scoped(&root.join("nope"), true),
        Some(true)
    );
    assert_eq!(
        exact_only.check_scoped(&root.join("src"), true),
        Some(false)
    );
    assert_eq!(
        exact_only.check_scoped(&root.join("src/deep"), true),
        Some(true)
    );
    assert_eq!(
        exact_only.check_scoped(&root.join("prefix"), true),
        Some(false)
    );
}

#[test]
fn dockerignore_file_loading_lossy_bytes_and_linear_time_safety()
-> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_docign_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp)?;

    assert!(DockerignoreMatcher::from_spec_file(&tmp, &tmp.join("missing")).is_none());
    assert!(DockerignoreMatcher::from_spec_file(&tmp, &tmp).is_none());

    let doc_file = tmp.join(".dockerignore");
    fs::write(
        &doc_file,
        b"\x1c*.log\r!\x1ckeep.log\r*.tmp\r\xff\xfe.bad\n",
    )?;
    let matcher = DockerignoreMatcher::from_spec_file(&tmp, &doc_file).expect_test();
    assert_eq!(
        matcher.check_scoped(&tmp.join("app.log"), false),
        Some(true)
    );
    assert_eq!(
        matcher.check_scoped(&tmp.join("keep.log"), false),
        Some(false)
    );
    assert_eq!(
        matcher.check_scoped(&tmp.join("cache.tmp"), false),
        Some(true)
    );

    // Pathological wildcard input executes in linear time without backtracking blowup
    let evil_pat = format!("{}z\n", "*a".repeat(40));
    let evil_matcher = DockerignoreMatcher::from_text(&tmp, &evil_pat).expect_test();
    let evil_name = "a".repeat(200);
    assert_eq!(evil_matcher.check_scoped(&tmp.join(evil_name), false), None);

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

trait ExpectTest<T> {
    fn expect_test(self) -> T;
}

impl<T> ExpectTest<T> for Option<T> {
    fn expect_test(self) -> T {
        match self {
            Some(v) => v,
            None => panic!("expected Some(DockerignoreMatcher) in unit test"),
        }
    }
}
