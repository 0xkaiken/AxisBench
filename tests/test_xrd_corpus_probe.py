"""The corpus probe must never write into the live index cache.

An index build in the live cache directory clears ``derived/`` under the running
app; the probe links the merged arrays into a private directory instead.
"""

from __future__ import annotations

import shutil

import pytest

from tools.xrd_corpus_probe import mirror_index_cache


def _live_cache(root):
    complete = root / "xrd-0123456789abcdef"
    (complete / "derived").mkdir(parents=True)
    for name in ("complete.json", "position.npy", "intensity.npy", "d_spacing.npy"):
        (complete / name).write_bytes(b"live")
    (complete / "derived" / "cmp-live.npy").write_bytes(b"live")
    (root / "xrd-unfinished").mkdir()
    (root / "xrd-unfinished" / "position.npy").write_bytes(b"partial")
    (root / "ftir-0123456789abcdef").mkdir()
    (root / "ftir-0123456789abcdef" / "complete.json").write_bytes(b"live")
    return complete


def test_mirror_links_complete_xrd_arrays_and_leaves_the_live_cache_alone(tmp_path):
    live_root, private_root = tmp_path / "live", tmp_path / "private"
    live_root.mkdir()
    private_root.mkdir()
    complete = _live_cache(live_root)
    try:
        mirrored = mirror_index_cache(live_root, private_root)
    except OSError as exc:  # Windows without symlink privilege
        pytest.skip(f"symlinks unavailable: {exc}")

    assert mirrored == [private_root / complete.name]
    target = mirrored[0]
    assert sorted(item.name for item in target.iterdir()) == ["complete.json", "d_spacing.npy", "intensity.npy", "position.npy"]
    assert all(item.is_symlink() for item in target.iterdir())
    assert not (target / "derived").exists()

    shutil.rmtree(private_root)
    assert (complete / "position.npy").read_bytes() == b"live"
    assert (complete / "derived" / "cmp-live.npy").read_bytes() == b"live"


def test_mirror_without_a_live_cache_links_nothing(tmp_path):
    assert mirror_index_cache(None, tmp_path) == []
    assert mirror_index_cache(tmp_path / "missing", tmp_path) == []
