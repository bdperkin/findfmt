//! Native `IgnoreSource` preset registry and per-source scoped matcher wrapper (#843).

use std::path::Path;

use crate::dockerignore::DockerignoreMatcher;
use crate::gitignore::GitignoreMatcher;
use crate::npm_files::PackageJsonFilesMatcher;

/// Built-in ignore sources evaluated natively in `findfmt_rs` without acquiring the GIL.
#[derive(Clone, Copy, Debug, Eq, Hash, PartialEq)]
pub(crate) enum NativeIgnoreSource {
    Gitignore,
    Docker,
    Eslint,
    Prettier,
    Npm,
    Stylelint,
    Helm,
    Terraform,
    Cf,
}

impl NativeIgnoreSource {
    /// Resolve a normalized ignore source preset name into a native source variant.
    pub(crate) fn from_name(name: &str) -> Option<Self> {
        match name.trim().to_ascii_lowercase().as_str() {
            "gitignore" => Some(Self::Gitignore),
            "docker" => Some(Self::Docker),
            "eslint" => Some(Self::Eslint),
            "prettier" => Some(Self::Prettier),
            "npm" => Some(Self::Npm),
            "stylelint" => Some(Self::Stylelint),
            "helm" => Some(Self::Helm),
            "terraform" => Some(Self::Terraform),
            "cf" => Some(Self::Cf),
            _ => None,
        }
    }

    /// Return the ignore filename discovered by this preset.
    pub(crate) const fn filename(self) -> &'static str {
        match self {
            Self::Gitignore => ".gitignore",
            Self::Docker => ".dockerignore",
            Self::Eslint => ".eslintignore",
            Self::Prettier => ".prettierignore",
            Self::Npm => ".npmignore",
            Self::Stylelint => ".stylelintignore",
            Self::Helm => ".helmignore",
            Self::Terraform => ".terraformignore",
            Self::Cf => ".cfignore",
        }
    }

    /// Return `true` when this source cascades across ancestor and child directories.
    pub(crate) const fn is_nested(self) -> bool {
        matches!(self, Self::Gitignore | Self::Npm)
    }

    /// Return the unique bitmask bit identifying this source during logical-OR evaluation.
    const fn bit(self) -> u16 {
        match self {
            Self::Gitignore => 1 << 0,
            Self::Docker => 1 << 1,
            Self::Eslint => 1 << 2,
            Self::Prettier => 1 << 3,
            Self::Npm => 1 << 4,
            Self::Stylelint => 1 << 5,
            Self::Helm => 1 << 6,
            Self::Terraform => 1 << 7,
            Self::Cf => 1 << 8,
        }
    }
}

/// Resolve the ordered, deduplicated list of active native ignore sources for traversal.
pub(crate) fn resolve_active_sources(
    respect_gitignore: bool,
    ignore_types: &[NativeIgnoreSource],
) -> Vec<NativeIgnoreSource> {
    let mut sources = Vec::with_capacity(ignore_types.len() + usize::from(respect_gitignore));
    if respect_gitignore {
        sources.push(NativeIgnoreSource::Gitignore);
    }
    for &src in ignore_types {
        if !sources.contains(&src) {
            sources.push(src);
        }
    }
    sources
}

/// Owning ignore source identity used to isolate `!` negations per source (#444, #843).
#[derive(Clone, Copy, Debug, Eq, Hash, PartialEq)]
pub(crate) enum SpecSourceKey {
    Builtin(NativeIgnoreSource),
    ExplicitFile,
}

impl SpecSourceKey {
    /// Return the bitmask bit for this source key.
    pub(crate) const fn bit(self) -> u16 {
        match self {
            Self::Builtin(src) => src.bit(),
            Self::ExplicitFile => 1 << 9,
        }
    }
}

/// Compiled dialect matcher held inside a [`ScopedIgnoreSpec`].
#[derive(Clone, Debug)]
pub(crate) enum IgnoreSpecMatcher {
    Gitignore(GitignoreMatcher),
    Dockerignore(DockerignoreMatcher),
    NpmPackageFiles(PackageJsonFilesMatcher),
}

/// Compiled ignore specification bound to its base directory and owning source.
#[derive(Clone, Debug)]
pub(crate) struct ScopedIgnoreSpec {
    pub(crate) source: SpecSourceKey,
    matcher: IgnoreSpecMatcher,
}

impl ScopedIgnoreSpec {
    /// Wrap a gitignore-dialect matcher under `source`.
    pub(crate) const fn gitignore(source: SpecSourceKey, matcher: GitignoreMatcher) -> Self {
        Self {
            source,
            matcher: IgnoreSpecMatcher::Gitignore(matcher),
        }
    }

    /// Wrap a `.dockerignore` matcher under the `docker` preset source.
    pub(crate) const fn dockerignore(matcher: DockerignoreMatcher) -> Self {
        Self {
            source: SpecSourceKey::Builtin(NativeIgnoreSource::Docker),
            matcher: IgnoreSpecMatcher::Dockerignore(matcher),
        }
    }

    /// Wrap a `package.json` `files` allowlist matcher under the `npm` preset source.
    pub(crate) const fn npm_package_files(matcher: PackageJsonFilesMatcher) -> Self {
        Self {
            source: SpecSourceKey::Builtin(NativeIgnoreSource::Npm),
            matcher: IgnoreSpecMatcher::NpmPackageFiles(matcher),
        }
    }

    /// Evaluate tri-state ignore decision for `candidate` beneath this spec's base directory.
    pub(crate) fn check_scoped(&self, candidate: &Path, is_dir: bool) -> Option<bool> {
        match &self.matcher {
            IgnoreSpecMatcher::Gitignore(m) => m.check_scoped(candidate, is_dir),
            IgnoreSpecMatcher::Dockerignore(m) => m.check_scoped(candidate, is_dir),
            IgnoreSpecMatcher::NpmPackageFiles(m) => m.check_scoped(candidate, is_dir),
        }
    }
}

/// Load and compile the ignore file for `source` inside `dir`, if present and non-empty.
pub(crate) fn load_source_spec(source: NativeIgnoreSource, dir: &Path) -> Option<ScopedIgnoreSpec> {
    let spec_file = dir.join(source.filename());
    match source {
        NativeIgnoreSource::Docker => {
            DockerignoreMatcher::from_spec_file(dir, &spec_file).map(ScopedIgnoreSpec::dockerignore)
        }
        _ => GitignoreMatcher::from_spec_file(dir, &spec_file)
            .map(|m| ScopedIgnoreSpec::gitignore(SpecSourceKey::Builtin(source), m)),
    }
}

/// Load a root `package.json` `files` allowlist spec when present in `root`.
pub(crate) fn load_root_npm_package_files(root: &Path) -> Option<ScopedIgnoreSpec> {
    PackageJsonFilesMatcher::from_spec_file(root, &root.join("package.json"))
        .map(ScopedIgnoreSpec::npm_package_files)
}

/// Evaluate hierarchical ignore specs per source (logical OR across sources, `#444`, `#843`).
pub(crate) fn is_path_ignored(entry_path: &Path, is_dir: bool, specs: &[ScopedIgnoreSpec]) -> bool {
    let mut decided_mask: u16 = 0;
    for spec in specs.iter().rev() {
        let bit = spec.source.bit();
        if (decided_mask & bit) != 0 {
            continue;
        }
        match spec.check_scoped(entry_path, is_dir) {
            Some(true) => return true,
            Some(false) => decided_mask |= bit,
            None => {}
        }
    }
    false
}
