"""Pluggable IgnoreSource contract, matcher protocol, and PathSpec adapter (#444)."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol, cast, runtime_checkable

from findfmt.exceptions import ConfigurationError

if TYPE_CHECKING:
    from pathlib import Path

    import pathspec
    from pathspec.util import CheckResult

    PathSpecType = pathspec.PathSpec[Any]
else:
    PathSpecType = Any

__all__ = [
    "CFIGNORE_SOURCE",
    "DOCKERIGNORE_SOURCE",
    "ESLINTIGNORE_SOURCE",
    "EXPLICIT_IGNORE_FILE_SOURCE_NAME",
    "GITIGNORE_SOURCE",
    "HELMIGNORE_SOURCE",
    "NPMIGNORE_SOURCE",
    "PRETTIERIGNORE_SOURCE",
    "STYLELINTIGNORE_SOURCE",
    "TERRAFORMIGNORE_SOURCE",
    "IgnoreDialect",
    "IgnoreFileLoader",
    "IgnoreMatcher",
    "IgnoreSource",
    "IgnoreSpecType",
    "PathSpecMatcher",
    "PathSpecType",
    "evaluate_ignore_spec",
    "get_spec_source_name",
    "is_path_ignored",
    "wrap_source_matcher",
]
EXPLICIT_IGNORE_FILE_SOURCE_NAME = ""


class IgnoreDialect(StrEnum):
    """Built-in ignore pattern syntax dialects."""

    GITIGNORE = "gitignore"
    DOCKERIGNORE = "dockerignore"


@runtime_checkable
class IgnoreMatcher(Protocol):
    """Protocol for compiled ignore rule matchers evaluated against relative paths."""

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        """Evaluate a root-relative POSIX path against this matcher.

        Args:
            rel_path: Entry path relative to the spec base directory using ``/`` separators.
            is_dir: Whether the entry is a directory.

        Returns:
            ``True`` if ignored, ``False`` if explicitly negated (re-included),
            or ``None`` if no rule in this matcher matched.
        """


class IgnoreFileLoader(Protocol):
    """Callable protocol for custom ignore file loaders (#444)."""

    def __call__(self, path: Path, /) -> IgnoreMatcher | None:
        """Load and compile an ignore file at ``path``, or return ``None`` if empty."""


if TYPE_CHECKING:
    IgnoreSpecType = IgnoreMatcher | PathSpecType
else:
    IgnoreSpecType = Any


@dataclass(frozen=True, slots=True)
class PathSpecMatcher:
    """``IgnoreMatcher`` adapter backed by a compiled ``pathspec.PathSpec``.

    Exposes ``match_file`` and ``check_file`` delegates for backward compatibility
    with callers inspecting raw ``PathSpec`` objects.
    """

    spec: PathSpecType
    source_name: str = IgnoreDialect.GITIGNORE.value

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        """Evaluate a relative POSIX path using gitignore trailing-slash directory semantics."""
        target_str = (rel_path + "/") if is_dir else rel_path
        check = self.spec.check_file(target_str)
        return None if check.include is None else bool(check.include)

    def match_file(self, file: str) -> bool:
        """Delegate ``match_file`` to the underlying ``pathspec.PathSpec``."""
        return bool(self.spec.match_file(file))

    def check_file(self, file: str) -> CheckResult[str]:
        """Delegate ``check_file`` to the underlying ``pathspec.PathSpec``."""
        return self.spec.check_file(file)


@dataclass(frozen=True, slots=True)
class _ScopedIgnoreMatcher:
    """Wrapper tagging a custom ``IgnoreMatcher`` with its owning source name."""

    matcher: IgnoreMatcher
    source_name: str

    def check_path(self, rel_path: str, *, is_dir: bool) -> bool | None:
        """Delegate path evaluation to the wrapped matcher."""
        return self.matcher.check_path(rel_path, is_dir=is_dir)


def _normalize_source_name(name: str) -> str:
    """Normalize an ignore source identifier by stripping whitespace and lowercasing."""
    return name.strip().lower()


def _validate_source_name(name: str) -> str:
    """Validate and normalize an ignore source identifier."""
    normalized = _normalize_source_name(name)
    if not normalized or "," in normalized:
        msg = f"Invalid ignore source name: {name!r}"
        raise ConfigurationError(msg)

    return normalized


def _validate_source_filename(filename: str) -> str:
    """Validate and normalize an ignore filename (single directory entry, no path separators)."""
    cleaned = filename.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or cleaned in {".", ".."}:
        msg = f"Invalid ignore source filename: {filename!r}"
        raise ConfigurationError(msg)

    return cleaned


def _validate_source_dialect(dialect: str) -> str:
    """Validate and normalize an ignore pattern dialect name."""
    normalized = dialect.strip().lower()
    if not normalized:
        msg = f"Invalid ignore source dialect: {dialect!r}"
        raise ConfigurationError(msg)

    return normalized


@dataclass(frozen=True, slots=True)
class IgnoreSource:
    """Declarative specification for a pluggable ignore file source (#444).

    Attributes:
        name: Canonical lowercase registry identifier (e.g. ``'gitignore'``).
        filename: Ignore filename discovered in directories (e.g. ``'.gitignore'``).
        dialect: Pattern syntax dialect identifier (e.g. ``'gitignore'``).
        nested: Whether files are discovered in child directories during descent
            (``True`` for gitignore-style nesting, ``False`` for root-only sources).
        loader: Optional custom file loader ``(path) -> IgnoreMatcher | None``.
            When ``None``, ``gitignore`` / ``gitwildmatch`` dialects use the built-in linear-time
            Thompson NFA loader, ``dockerignore`` uses ``DockerignoreMatcher``, and other custom
            dialects fall back to ``pathspec``.
    """

    name: str
    filename: str
    dialect: str = IgnoreDialect.GITIGNORE.value
    nested: bool = True
    loader: IgnoreFileLoader | None = None

    def __post_init__(self) -> None:
        """Validate and normalize source metadata fields.

        Raises:
            TypeError: If ``loader`` is neither ``None`` nor callable.
            ConfigurationError: If ``name``, ``filename``, or ``dialect`` is invalid.
        """
        if self.loader is not None and not callable(self.loader):
            msg = "IgnoreSource loader must be callable or None"
            raise TypeError(msg)

        object.__setattr__(self, "name", _validate_source_name(self.name))
        object.__setattr__(self, "filename", _validate_source_filename(self.filename))
        object.__setattr__(self, "dialect", _validate_source_dialect(self.dialect))


GITIGNORE_SOURCE = IgnoreSource(
    name=IgnoreDialect.GITIGNORE.value,
    filename=".gitignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=True,
)
ESLINTIGNORE_SOURCE = IgnoreSource(
    name="eslint",
    filename=".eslintignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)
PRETTIERIGNORE_SOURCE = IgnoreSource(
    name="prettier",
    filename=".prettierignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)
NPMIGNORE_SOURCE = IgnoreSource(
    name="npm",
    filename=".npmignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=True,
)
STYLELINTIGNORE_SOURCE = IgnoreSource(
    name="stylelint",
    filename=".stylelintignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)
DOCKERIGNORE_SOURCE = IgnoreSource(
    name="docker",
    filename=".dockerignore",
    dialect=IgnoreDialect.DOCKERIGNORE.value,
    nested=False,
)
HELMIGNORE_SOURCE = IgnoreSource(
    name="helm",
    filename=".helmignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)
TERRAFORMIGNORE_SOURCE = IgnoreSource(
    name="terraform",
    filename=".terraformignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)
CFIGNORE_SOURCE = IgnoreSource(
    name="cf",
    filename=".cfignore",
    dialect=IgnoreDialect.GITIGNORE.value,
    nested=False,
)


def wrap_source_matcher(matcher: IgnoreMatcher, source_name: str) -> IgnoreMatcher:
    """Ensure ``matcher`` carries ``source_name`` metadata for per-source evaluation."""
    if isinstance(matcher, PathSpecMatcher):
        if matcher.source_name == source_name:
            return matcher

        return PathSpecMatcher(spec=matcher.spec, source_name=source_name)

    if isinstance(matcher, _ScopedIgnoreMatcher) and matcher.source_name == source_name:
        return matcher

    return _ScopedIgnoreMatcher(matcher=matcher, source_name=source_name)


def get_spec_source_name(spec: IgnoreSpecType) -> str:
    """Return the owning source name for a compiled spec (defaults to ``'gitignore'``)."""
    source_name = getattr(spec, "source_name", None)
    return source_name if isinstance(source_name, str) else GITIGNORE_SOURCE.name


@functools.lru_cache(maxsize=1024)
def _base_dir_prefix(base_dir: Path) -> tuple[str, str]:
    """Return cached `(base_posix, trailing_slash_prefix)` for an ignore spec base directory."""
    base_str = base_dir.as_posix()
    prefix = base_str if base_str.endswith("/") else base_str + "/"
    return base_str, prefix


def evaluate_ignore_spec(
    spec: IgnoreSpecType,
    rel_path: str,
    *,
    is_dir: bool,
) -> bool | None:
    """Evaluate a compiled ``IgnoreMatcher`` or raw ``pathspec.PathSpec`` against ``rel_path``."""
    if isinstance(spec, (PathSpecMatcher, _ScopedIgnoreMatcher)):
        result = spec.check_path(rel_path, is_dir=is_dir)
        return None if result is None else bool(result)

    check_path = getattr(spec, "check_path", None)
    if callable(check_path):
        result = check_path(rel_path, is_dir=is_dir)
        return None if result is None else bool(result)

    target_str = (rel_path + "/") if is_dir else rel_path
    check = cast("PathSpecType", spec).check_file(target_str)
    return None if check.include is None else bool(check.include)


def is_path_ignored(
    entry_path: Path,
    *,
    is_dir: bool,
    specs: tuple[tuple[Path, IgnoreSpecType], ...],
) -> bool:
    """Check if an entry matches any active ignore source.

    Evaluates specs in reverse hierarchical order (deepest to shallowest) independently
    per ignore source (logical OR across sources): a negation (``!``) overrides shallower
    rules within the same source without overriding exclusions from other active sources.
    """
    if not specs:
        return False

    entry_str = entry_path.as_posix()
    decided_sources: set[str] = set()
    for base_dir, spec in reversed(specs):
        source_name = get_spec_source_name(spec)
        if source_name in decided_sources:
            continue

        base_str, prefix = _base_dir_prefix(base_dir)
        if entry_str.startswith(prefix):
            rel_str = entry_str[len(prefix) :]
        elif entry_str == base_str:
            rel_str = ""
        else:
            continue

        decision = evaluate_ignore_spec(spec, rel_str, is_dir=is_dir)
        if decision is True:
            return True

        if decision is False:
            decided_sources.add(source_name)

    return False
