"""Journal files are pickled state, so only the service account may touch them."""

from __future__ import annotations

import os
import pickle

import pytest

from backend.store import ProjectStore

posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX permissions and symlinks")


def test_a_normal_journal_still_round_trips(tmp_path):
    journal = tmp_path / "journal"
    store = ProjectStore(journal_dir=journal)

    project_id = store.put({"datasets": {}, "results": {}}, owner_id="u_local")
    # Forget the in-memory copy so the read has to come from disk.
    store._projects.pop(project_id)
    store._owners.pop(project_id)

    restored = store.get(project_id, owner_id="u_local")

    assert restored is not None
    assert restored["datasets"] == {}


@posix_only
def test_journal_directory_is_private(tmp_path):
    journal = tmp_path / "journal"

    ProjectStore(journal_dir=journal)

    assert journal.stat().st_mode & 0o777 == 0o700


@posix_only
def test_a_symlinked_journal_is_refused(tmp_path):
    journal = tmp_path / "journal"
    store = ProjectStore(journal_dir=journal)
    project_id = "abc123"

    outside = tmp_path / "outside.bin"
    outside.write_bytes(
        pickle.dumps({"project_id": project_id, "owner_id": "u_local", "state": {"datasets": {}}})
    )
    (journal / f"{project_id}.msjournal").symlink_to(outside)

    assert store._read_journal(project_id, "u_local") is None
