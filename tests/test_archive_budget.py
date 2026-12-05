"""Archive extraction must bound member count, expanded size and ratio.

A small download that expands to fill the disk is as damaging as a path
traversal, and the name checks alone did not stop it.
"""

from __future__ import annotations

import io
import tarfile
import zipfile

import pytest

from core.archive_safety import safe_extract_tar, safe_extract_zip


def _zip(names: list[str]) -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, b"payload")
    buffer.seek(0)
    return buffer


def test_zip_member_count_limit(tmp_path):
    with zipfile.ZipFile(_zip(["a.txt", "b.txt", "c.txt"])) as archive:
        with pytest.raises(ValueError, match="members"):
            safe_extract_zip(archive, tmp_path, max_members=2)


def test_zip_expanded_size_limit(tmp_path):
    with zipfile.ZipFile(_zip(["a.txt"])) as archive:
        with pytest.raises(ValueError, match="expands to"):
            safe_extract_zip(archive, tmp_path, max_expanded_bytes=1)


def test_zip_compression_ratio_limit(tmp_path):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("zeros.bin", b"\0" * 500_000)
    buffer.seek(0)

    with zipfile.ZipFile(buffer) as archive:
        with pytest.raises(ValueError, match="compression ratio"):
            safe_extract_zip(archive, tmp_path, max_ratio=5)


def test_defaults_still_extract_an_ordinary_archive(tmp_path):
    with zipfile.ZipFile(_zip(["a.txt", "nested/b.txt"])) as archive:
        safe_extract_zip(archive, tmp_path)

    assert (tmp_path / "a.txt").read_bytes() == b"payload"
    assert (tmp_path / "nested" / "b.txt").read_bytes() == b"payload"


def _tar(names: list[str]) -> io.BytesIO:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 7
            archive.addfile(info, io.BytesIO(b"payload"))
    buffer.seek(0)
    return buffer


def test_tar_member_count_limit(tmp_path):
    with tarfile.open(fileobj=_tar(["a.txt", "b.txt", "c.txt"])) as archive:
        with pytest.raises(ValueError, match="members"):
            safe_extract_tar(archive, tmp_path, max_members=2)


def test_tar_expanded_size_limit(tmp_path):
    with tarfile.open(fileobj=_tar(["a.txt"])) as archive:
        with pytest.raises(ValueError, match="expands to"):
            safe_extract_tar(archive, tmp_path, max_expanded_bytes=1)
