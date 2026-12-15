import os
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Literal, NoReturn, final

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

from findfmt.classifiers.magic_rust_backends import RustFeatureStatusCode
from findfmt.classifiers.tree_magic_backend import TreeMagicStatusCode
from findfmt.models import FileInfo, TraversalConfig

@final
class RustFileIterator(Iterator[FileInfo]):
    def __new__(cls) -> NoReturn: ...
    @override
    def __iter__(self) -> RustFileIterator: ...
    @override
    def __next__(self) -> FileInfo: ...

def backend_name() -> Literal["rust"]: ...
def rust_ext_version() -> str: ...
def guess_mime_rs(path: str) -> str | None: ...
def infer_buffer_rs(data: bytes) -> tuple[str, str] | None: ...
def file_format_status_rs() -> RustFeatureStatusCode: ...
def file_format_buffer_rs(data: bytes) -> tuple[str, str] | None: ...
def file_format_path_rs(path: Path | str) -> tuple[str, str] | None: ...
def mimetype_detector_status_rs() -> RustFeatureStatusCode: ...
def mimetype_detector_buffer_rs(data: bytes) -> tuple[str, str, list[str]] | None: ...
def tree_magic_status_rs() -> tuple[TreeMagicStatusCode, str | None]: ...
def tree_magic_buffer_rs(data: bytes) -> tuple[str, list[str]] | None: ...
def magika_status_rs() -> RustFeatureStatusCode: ...
def magika_buffer_rs(data: bytes) -> tuple[str, str, list[str], bool] | None: ...
def magika_path_rs(path: Path | str) -> tuple[str, str, list[str], bool] | None: ...
def magika_batch_paths_rs(
    paths: Iterable[Path | str],
) -> list[tuple[str, str, list[str], bool] | None]: ...
def find_files_rs(
    config: TraversalConfig,
    *,
    on_error: Callable[[OSError], None] | None = None,
) -> RustFileIterator: ...
def find_files(
    config: TraversalConfig,
    *,
    on_error: Callable[[OSError], None] | None = None,
) -> RustFileIterator: ...
def classify_file_rs(
    path: Path,
    root_path: Path | None = None,
    prefix: Path | None = None,
    accumulated_size: int | None = None,
    *,
    entry: os.DirEntry[str] | None = None,
    follow_symlinks: bool = False,
    classifiers: Iterable[str] | str | None = None,
) -> FileInfo: ...
def classify_file(
    path: Path,
    root_path: Path | None = None,
    prefix: Path | None = None,
    accumulated_size: int | None = None,
    *,
    entry: os.DirEntry[str] | None = None,
    follow_symlinks: bool = False,
    classifiers: Iterable[str] | str | None = None,
) -> FileInfo: ...
def classify_batch_rs(
    candidates: Iterable[tuple[Path, os.DirEntry[str] | None, int | None]],
    *,
    root_path: Path | None = None,
    prefix: Path | None = None,
    follow_symlinks: bool = False,
    include_tags: Iterable[str] | None = None,
    exclude_tags: Iterable[str] | None = None,
    all_tags: bool = False,
    shebang_filter: str | None = None,
    classifiers: Iterable[str] | str | None = None,
) -> list[FileInfo]: ...
