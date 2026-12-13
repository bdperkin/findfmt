//! Unit tests for `findfmt_rs::tags` (#583).

use super::*;

#[test]
fn splitext_and_tag_registry_lookup_parity() {
    assert_eq!(py_splitext(".bashrc"), (".bashrc".into(), String::new()));
    assert_eq!(py_splitext(".hidden.py"), (".hidden".into(), ".py".into()));
    assert_eq!(
        py_splitext("archive.tar.gz"),
        ("archive.tar".into(), ".gz".into())
    );

    let reg = TagRegistry::sample_registry();
    assert!(
        reg.tags_from_filename("Dockerfile.prod")
            .contains("dockerfile")
    );
    assert!(reg.tags_from_filename("app.PY").contains("python"));
    assert!(
        reg.tags_from_interpreter("/usr/bin/python3.12.1")
            .contains("python3")
    );
    let expected_interp_tags: BTreeSet<String> =
        reg.interpreters.values().flatten().cloned().collect();
    assert_eq!(reg.interpreter_tags, expected_interp_tags);
    assert!(reg.interpreter_tags.contains("python"));
    assert!(reg.interpreter_tags.contains("bash"));

    for (input, expected) in [
        ("https://example.com", None),
        (
            "http://example.com/pkg/app.py;type=a",
            Some("text/x-python"),
        ),
        ("bundle.tgz", Some("application/x-tar")),
        ("data:,hello", Some("text/plain")),
        ("data:image/png;base64,iVBORw0KGgo=", Some("image/png")),
        ("data:hello", None),
        (
            "https://example.com/pkg/app.py?v=1#top",
            Some("text/x-python"),
        ),
        ("http:report.py;v=1", Some("text/x-python")),
        (" https:report.py?download=1", Some("text/x-python")),
        ("file:///pkg/report.py", Some("text/x-python")),
    ] {
        assert_eq!(reg.guess_mime_type(input), expected.map(String::from));
    }
    let _ = reg.guess_mime_type(r"C:\pkg\report.py");
    let _ = reg.guess_mime_type(r"C:\pkg\report.py:ads");
}

#[test]
fn mime_case_fallback_and_live_python_db_lookup() {
    let mut case_reg = TagRegistry::sample_registry();
    case_reg
        .mime_types_strict
        .insert(".PY".into(), "text/x-upper-py".into());
    case_reg
        .mime_types_strict
        .insert(String::new(), "application/x-extensionless".into());
    assert_eq!(
        case_reg.guess_mime_type("report.PY"),
        Some("text/x-python".into())
    );
    assert_eq!(
        case_reg.guess_mime_type("README"),
        Some("application/x-extensionless".into())
    );
    Python::initialize();
    Python::attach(|py| {
        if let Ok(mime_mod) = py.import("mimetypes") {
            let _ = mime_mod.setattr("_db", py.None());
        }
        if let Ok(cache) = LiveMimeDb::from_python(py) {
            assert_eq!(
                cache.guess_mime_type("data:text/plain,hello"),
                Some("text/plain".into())
            );
            assert!(cache.guess_mime_type("main.py").is_some());
        }
        assert!(LiveMimeDb::from_python(py).is_ok());
    });
}

#[test]
fn filter_criteria_evaluation_and_directory_tag_exemption() {
    let tags: BTreeSet<String> = ["file", "python", "text"]
        .into_iter()
        .map(String::from)
        .collect();
    let mut crit = FilterCriteria {
        include_tags: ["python", "text"].into_iter().map(String::from).collect(),
        exclude_tags: BTreeSet::new(),
        all_tags: true,
        shebang_filter: Some("python3".into()),
    };
    assert!(crit.is_active());
    assert!(crit.matches(&tags, Some("#!/usr/bin/env python3"), false));
    assert!(!crit.matches(&tags, None, false));
    crit.exclude_tags.insert("text".into());
    assert!(!crit.matches(&tags, Some("#!/usr/bin/env python3"), false));
    assert!(crit.matches(&tags, None, true));

    let dir_tagged: BTreeSet<String> = ["file", "directory", "mime:directory/x-vcard"]
        .into_iter()
        .map(String::from)
        .collect();
    assert!(crit.matches(&dir_tagged, None, false));
}
