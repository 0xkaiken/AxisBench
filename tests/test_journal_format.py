"""Journals are JSON on disk; a pickle is only read once, during migration."""

from __future__ import annotations

import json
import os
import pickle
import time

from backend.store import ProjectStore


def _legacy_pickle(project_id: str, *, owner_id: str = "u_local") -> bytes:
    return pickle.dumps(
        {
            "journal_version": 1,
            "project_id": project_id,
            "owner_id": owner_id,
            "saved_at_utc": "2026-10-01T00:00:00+00:00",
            "state": {"datasets": {}, "results": {}},
        },
        protocol=pickle.HIGHEST_PROTOCOL,
    )


def test_a_new_journal_is_json_on_disk(tmp_path):
    journal = tmp_path / "journal"
    store = ProjectStore(journal_dir=journal)

    project_id = store.put({"datasets": {}, "results": {}}, owner_id="u_local")
    path = store.journal_path(project_id, "u_local")
    raw = path.read_bytes()

    assert raw.lstrip().startswith(b"{")
    payload = json.loads(raw.decode("utf-8"))
    assert payload["journal_format"] == "materialscope-journal"
    assert payload["project_id"] == project_id
    assert payload["state"]["datasets"] == {}


def test_a_legacy_pickle_from_before_start_is_migrated(tmp_path):
    journal = tmp_path / "journal"
    journal.mkdir()
    project_id = "legacy01"
    path = journal / f"{project_id}.msjournal"
    path.write_bytes(_legacy_pickle(project_id))
    old = time.time() - 3600
    os.utime(path, (old, old))

    store = ProjectStore(journal_dir=journal)
    restored = store._read_journal(project_id, "u_local")

    assert restored == {"datasets": {}, "results": {}}
    # Reading migrated it, so the next start never touches pickle.
    assert path.read_bytes().lstrip().startswith(b"{")
    assert json.loads(path.read_text(encoding="utf-8"))["journal_format"] == "materialscope-journal"


def test_a_pickle_written_after_start_is_refused(tmp_path):
    journal = tmp_path / "journal"
    store = ProjectStore(journal_dir=journal)
    project_id = "injected01"
    path = journal / f"{project_id}.msjournal"
    path.write_bytes(_legacy_pickle(project_id))
    future = time.time() + 60
    os.utime(path, (future, future))

    assert store._read_journal(project_id, "u_local") is None
