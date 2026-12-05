"""Safe archive extraction for remotely fetched library packages.

Both the ingest tooling (``tools/library_ingest/common.py``) and the runtime
library installer (``core/reference_library.py``) unpack archives downloaded
from remote feed sources. Plain ``extractall`` trusts member names, which
allows ZipSlip/tar-slip writes outside the target directory plus link and
device members. The helpers here validate every member before anything is
written.

Validation is manual (not ``tarfile`` ``filter="data"``) because the
``filter`` keyword exists only on Python 3.12+ while this project supports
``>=3.11``; manual checks behave identically on both CI legs.
"""

from __future__ import annotations

import tarfile
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

# A member name can be safe and the archive still hostile: a "zip bomb" is a
# small download that expands to fill the disk or the process. Library packs
# are large (the hosted library is ~18 GB overall), so the ceilings are
# generous but finite.
MAX_ARCHIVE_MEMBERS = 200_000
MAX_ARCHIVE_EXPANDED_BYTES = 8 * 1024 * 1024 * 1024
MAX_ARCHIVE_COMPRESSION_RATIO = 200


def _reject_unsafe_name(member: str) -> None:
    """Raise ValueError unless ``member`` is a portable relative archive path."""
    if not member:
        raise ValueError("Archive member has unsafe path: <empty>")
    if "\x00" in member:
        raise ValueError(f"Archive member has unsafe path: {member!r}")
    if PurePosixPath(member).is_absolute():
        raise ValueError(f"Archive member has unsafe path: {member}")
    windows = PureWindowsPath(member)
    if windows.drive or windows.root:
        raise ValueError(f"Archive member has unsafe path: {member}")
    if any(part == ".." for part in windows.parts):
        raise ValueError(f"Archive member has unsafe path: {member}")


def _resolve_within(target_dir: Path, member: str) -> Path:
    """Resolve ``member`` under ``target_dir``; raise ValueError on escape."""
    root = target_dir.resolve()
    resolved = (root / member).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"Archive member escapes target directory: {member}")
    return resolved


def _check_archive_budget(
    *,
    member_count: int,
    expanded_bytes: int,
    compressed_bytes: int | None,
    max_members: int,
    max_expanded_bytes: int,
    max_ratio: int | None,
) -> None:
    """Reject an archive whose declared contents exceed the ceilings."""
    if member_count > max_members:
        raise ValueError(
            f"Archive has {member_count} members; the limit is {max_members}."
        )
    if expanded_bytes > max_expanded_bytes:
        raise ValueError(
            f"Archive expands to {expanded_bytes} bytes; the limit is {max_expanded_bytes}."
        )
    if compressed_bytes and max_ratio:
        ratio = expanded_bytes / compressed_bytes
        if ratio > max_ratio:
            raise ValueError(
                f"Archive compression ratio {ratio:.0f}:1 exceeds the {max_ratio}:1 limit."
            )


def safe_extract_zip(
    archive: zipfile.ZipFile,
    target_dir: Path,
    *,
    max_members: int = MAX_ARCHIVE_MEMBERS,
    max_expanded_bytes: int = MAX_ARCHIVE_EXPANDED_BYTES,
    max_ratio: int = MAX_ARCHIVE_COMPRESSION_RATIO,
) -> None:
    """Extract ``archive`` into ``target_dir`` after validating every member."""
    members = archive.infolist()
    _check_archive_budget(
        member_count=len(members),
        expanded_bytes=sum(info.file_size for info in members),
        compressed_bytes=sum(info.compress_size for info in members),
        max_members=max_members,
        max_expanded_bytes=max_expanded_bytes,
        max_ratio=max_ratio,
    )
    for info in members:
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError(f"Archive member is a link: {info.filename}")
        _reject_unsafe_name(info.filename)
        _resolve_within(target_dir, info.filename)
    archive.extractall(target_dir)


def safe_extract_tar(
    archive: tarfile.TarFile,
    target_dir: Path,
    *,
    max_members: int = MAX_ARCHIVE_MEMBERS,
    max_expanded_bytes: int = MAX_ARCHIVE_EXPANDED_BYTES,
) -> None:
    """Extract ``archive`` into ``target_dir`` after validating every member.

    Tar streams do not carry a reliable compressed size, so only the member
    count and the declared expanded size are checked here.
    """
    members = archive.getmembers()
    _check_archive_budget(
        member_count=len(members),
        expanded_bytes=sum(member.size for member in members),
        compressed_bytes=None,
        max_members=max_members,
        max_expanded_bytes=max_expanded_bytes,
        max_ratio=None,
    )
    for member in members:
        _reject_unsafe_name(member.name)
        _resolve_within(target_dir, member.name)
        if not (member.isdir() or member.isreg()):
            raise ValueError(f"Archive member has unsafe type: {member.name}")
    archive.extractall(target_dir)
