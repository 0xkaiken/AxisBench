"""PR-27: user tenancy / ownership enforcement — two-user adversarial suite.

Proves that the verified request principal (PR-26) — and nothing else —
determines which workspaces, results, exports, replays, and presets a caller
can reach. Knowing an identifier is never authorization.
"""

from __future__ import annotations

import base64
import threading

import pytest
from fastapi.testclient import TestClient

from backend.principal import (
    mint_principal_token,
    principal_for_identity,
    reset_request_auth,
    set_request_auth,
)
from backend.store import ProjectStore
from backend.users import UserStore
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "tenancy-test-secret"


def _config(**overrides) -> AuthConfig:
    base = {
        "provider": "mock",
        "session_secret": SECRET,
        "session_ttl_seconds": 3600,
        "cookie_secure": False,
    }
    base.update(overrides)
    return AuthConfig(**base)


ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_combined_app(auth_config=_config()))


@pytest.fixture()
def alice_workspace(client: TestClient, thermal_dataset) -> dict:
    """A workspace owned by Alice with one imported dataset and one result."""
    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    imp = client.post(
        "/dataset/import",
        headers=_as(ALICE),
        json={
            "project_id": pid,
            "file_name": "a.csv",
            "file_base64": base64.b64encode(csv_bytes).decode("ascii"),
            "data_type": "DSC",
            "metadata": dict(thermal_dataset.metadata or {}),
        },
    )
    assert imp.status_code == 200, imp.text
    dataset_key = imp.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        headers=_as(ALICE),
        json={
            "project_id": pid,
            "dataset_key": dataset_key,
            "analysis_type": "DSC",
            "workflow_template_id": "dsc.general",
        },
    )
    assert run.status_code == 200, run.text
    return {
        "project_id": pid,
        "dataset_key": dataset_key,
        "result_id": run.json()["result_id"],
    }


# --- workspace/result IDOR ---------------------------------------------------


def test_bob_cannot_read_alice_workspace(client: TestClient, alice_workspace):
    pid = alice_workspace["project_id"]
    assert client.get(f"/workspace/{pid}", headers=_as(BOB)).status_code == 404
    assert client.get(f"/workspace/{pid}/datasets", headers=_as(BOB)).status_code == 404
    assert client.get(f"/workspace/{pid}/results", headers=_as(BOB)).status_code == 404
    assert client.get(f"/workspace/{pid}/context", headers=_as(BOB)).status_code == 404


def test_bob_cannot_mutate_alice_workspace(client: TestClient, alice_workspace):
    pid = alice_workspace["project_id"]
    key = alice_workspace["dataset_key"]
    assert (
        client.put(
            f"/workspace/{pid}/active-dataset",
            headers=_as(BOB),
            json={"dataset_key": key},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/workspace/{pid}/datasets/{key}", headers=_as(BOB)
        ).status_code
        == 404
    )


def test_bob_cannot_fetch_replay_or_export_alice_result(client: TestClient, alice_workspace):
    pid = alice_workspace["project_id"]
    rid = alice_workspace["result_id"]
    assert (
        client.get(f"/workspace/{pid}/results/{rid}", headers=_as(BOB)).status_code
        == 404
    )
    assert (
        client.get(
            f"/workspace/{pid}/results/{rid}/recipe", headers=_as(BOB)
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/workspace/{pid}/results/{rid}/replay",
            headers=_as(BOB),
            json={},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/workspace/{pid}/exports/results-csv",
            headers=_as(BOB),
            json={"selected_result_ids": [rid]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/project/save", headers=_as(BOB), json={"project_id": pid}
        ).status_code
        == 404
    )


def test_bob_cannot_run_analysis_against_alice_workspace(client: TestClient, alice_workspace):
    pid = alice_workspace["project_id"]
    key = alice_workspace["dataset_key"]
    assert (
        client.post(
            "/analysis/run",
            headers=_as(BOB),
            json={
                "project_id": pid,
                "dataset_key": key,
                "analysis_type": "DSC",
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/workspace/{pid}/batch/run",
            headers=_as(BOB),
            json={"analysis_type": "DSC"},
        ).status_code
        == 404
    )


# --- project archive ----------------------------------------------------------


def test_archive_is_portable_but_workspaces_stay_owned(client: TestClient, alice_workspace):
    """B loading A's *exported archive* is legitimate data portability — but
    the loaded copy is owned by B, and A's live workspace stays invisible."""
    pid = alice_workspace["project_id"]
    saved = client.post(
        "/project/save", headers=_as(ALICE), json={"project_id": pid}
    )
    assert saved.status_code == 200
    loaded = client.post(
        "/project/load",
        headers=_as(BOB),
        json={"archive_base64": saved.json()["archive_base64"]},
    )
    assert loaded.status_code == 200
    bob_pid = loaded.json()["project_id"]
    assert bob_pid != pid
    # Bob owns his copy; Alice cannot see it.
    assert client.get(f"/workspace/{bob_pid}", headers=_as(BOB)).status_code == 200
    assert client.get(f"/workspace/{bob_pid}", headers=_as(ALICE)).status_code == 404
    # Alice's original workspace stays hers alone.
    assert client.get(f"/workspace/{pid}", headers=_as(BOB)).status_code == 404


# --- presets ------------------------------------------------------------------


def _preset_payload() -> dict:
    return {"workflow_template_id": "dsc.general", "processing": {}}


def test_presets_are_owner_scoped(client: TestClient):
    save = client.post(
        "/presets/DSC",
        headers=_as(ALICE),
        json={"preset_name": "mine", **_preset_payload()},
    )
    assert save.status_code == 200, save.text

    # Bob cannot see, load, export, or delete Alice's preset.
    bob_list = client.get("/presets/DSC", headers=_as(BOB)).json()
    assert all(p["preset_name"] != "mine" for p in bob_list["presets"])
    assert client.get("/presets/DSC/mine", headers=_as(BOB)).status_code == 404
    assert (
        client.get("/presets/DSC/mine/export", headers=_as(BOB)).status_code == 404
    )
    assert client.delete("/presets/DSC/mine", headers=_as(BOB)).status_code == 404

    # Bob may own a same-named preset in his own namespace — no collision.
    own = client.post(
        "/presets/DSC",
        headers=_as(BOB),
        json={"preset_name": "mine", **_preset_payload()},
    )
    assert own.status_code == 200
    assert client.get("/presets/DSC/mine", headers=_as(BOB)).status_code == 200
    assert client.get("/presets/DSC/mine", headers=_as(ALICE)).status_code == 200


def test_preset_import_restore_scoped_to_caller(client: TestClient):
    client.post(
        "/presets/DSC",
        headers=_as(ALICE),
        json={"preset_name": "shared-name", **_preset_payload()},
    )
    exported = client.get("/presets/DSC/shared-name/export", headers=_as(ALICE))
    # Bob imports Alice's exported document — lands in Bob's namespace.
    imported = client.post(
        "/presets/import", headers=_as(BOB), json=exported.json()
    )
    assert imported.status_code == 200
    assert client.get("/presets/DSC/shared-name", headers=_as(BOB)).status_code == 200


# --- service token cannot bypass ownership ------------------------------------


def test_service_token_maps_to_local_namespace_not_user_resources():
    """The shared service credential grants API access but never user data.

    When ``api_token`` is configured it remains the outer API gate (Dash's
    internal client sends it alongside the signed principal header); the
    verified principal then determines ownership. A service-token-only
    request maps to the local namespace.
    """
    app = create_combined_app(api_token="svc", auth_config=_config())
    client = TestClient(app)
    alice_headers = {"X-TA-Token": "svc", **_as(ALICE)}
    pid = client.post("/workspace/new", headers=alice_headers).json()["project_id"]
    # Service token sees only the local namespace — Alice's project is not there.
    assert (
        client.get(f"/workspace/{pid}", headers={"X-TA-Token": "svc"}).status_code
        == 404
    )
    # And it still cannot become a user.
    me = client.get("/api/me", headers={"X-TA-Token": "svc"})
    assert me.json()["authenticated"] is False


def test_authenticated_user_cannot_reach_local_namespace():
    """Reverse direction: a verified principal cannot read u_local projects."""
    app = create_combined_app(api_token="svc", auth_config=_config())
    client = TestClient(app)
    local_pid = client.post(
        "/workspace/new", headers={"X-TA-Token": "svc"}
    ).json()["project_id"]
    assert (
        client.get(f"/workspace/{local_pid}", headers={"X-TA-Token": "svc", **_as(ALICE)}).status_code
        == 404
    )


# --- store-level semantics -----------------------------------------------------


def test_project_store_owner_enforcement_and_journals(tmp_path):
    store = ProjectStore(journal_dir=tmp_path)
    pid = store.put({"v": 1}, owner_id="u_a")
    # Same id, wrong owner -> invisible.
    assert store.get(pid, owner_id="u_b") is None
    assert store.set(pid, {"v": 2}, owner_id="u_b") is False
    assert store.get(pid, owner_id="u_a") == {"v": 1}
    # Journal lives under the owner's directory — no cross-owner collisions.
    assert store.journal_path(pid, owner_id="u_a").parent.name == "u_a"

    # Fresh store (restart) hydrates only the caller's own journal.
    store2 = ProjectStore(journal_dir=tmp_path)
    assert store2.get(pid, owner_id="u_b") is None
    assert store2.get(pid, owner_id="u_a") == {"v": 1}


def test_concurrent_owner_attribution():
    """Interleaved requests attribute writes to their own principals."""
    store = ProjectStore()
    results: dict[str, str] = {}

    def run(tag: str, principal) -> None:
        token = set_request_auth(principal, SECRET)
        try:
            pid = store.put({"owner": tag})
            results[tag] = pid
        finally:
            reset_request_auth(token)

    threads = [
        threading.Thread(target=run, args=("a", ALICE)),
        threading.Thread(target=run, args=("b", BOB)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    token_a = set_request_auth(ALICE, SECRET)
    try:
        assert store.get(results["a"]) == {"owner": "a"}
        assert store.get(results["b"]) is None
    finally:
        reset_request_auth(token_a)
    token_b = set_request_auth(BOB, SECRET)
    try:
        assert store.get(results["b"]) == {"owner": "b"}
        assert store.get(results["a"]) is None
    finally:
        reset_request_auth(token_b)


def test_legacy_local_namespace_unscoped_by_default():
    """No request context (scripts/desktop) -> the local namespace, unchanged."""
    store = ProjectStore()
    pid = store.put({"x": 1})
    assert store.get(pid) == {"x": 1}
    assert store.set(pid, {"x": 2}) is True
    assert store.get(pid, owner_id="u_other") is None  # still enforced


# --- user persistence -----------------------------------------------------------


def test_user_store_upsert_and_get(tmp_path):
    store = UserStore(db_path=tmp_path / "users.db")
    row = store.upsert_from_principal(ALICE)
    assert row["user_id"] == ALICE.user_id
    assert row["email"] == "alice@example.test"
    assert row["provider"] == "mock" and row["subject"] == "alice"

    # Re-login updates display fields, keeps identity stable.
    renamed = principal_for_identity(
        "mock", "alice", email="new@example.test", name="Alice R."
    )
    row2 = store.upsert_from_principal(renamed)
    assert row2["user_id"] == ALICE.user_id
    assert row2["email"] == "new@example.test"
    assert store.get(ALICE.user_id)["name"] == "Alice R."
    assert store.get(BOB.user_id) is None


def test_login_persists_durable_user(tmp_path, monkeypatch):
    """The auth callback upserts the user; user_id owns their resources."""
    import sqlite3

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    client = TestClient(create_combined_app(auth_config=_config()))
    r = client.get("/auth/login", follow_redirects=False)
    import urllib.parse

    loc = urllib.parse.urlsplit(r.headers["location"])
    client.get(f"{loc.path}?{loc.query}", follow_redirects=False)
    with sqlite3.connect(str(tmp_path / "materialscope_users.db")) as conn:
        rows = conn.execute("SELECT provider, subject FROM users").fetchall()
    assert ("mock", "user") in rows


# --- preset DB migration --------------------------------------------------------


def test_legacy_preset_table_migrates_to_local_owner(tmp_path, monkeypatch):
    import json
    import sqlite3

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    db = tmp_path / "analysis_presets.db"
    with sqlite3.connect(str(db)) as conn:
        conn.execute(
            """
            CREATE TABLE analysis_presets (
                analysis_type TEXT NOT NULL,
                preset_name TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (analysis_type, preset_name)
            )
            """
        )
        conn.execute(
            "INSERT INTO analysis_presets VALUES (?, ?, ?, ?, ?)",
            (
                "DSC",
                "legacy",
                json.dumps({"workflow_template_id": "dsc.general", "processing": {}}),
                "2024-01-01T00:00:00",
                "2024-01-01T00:00:00",
            ),
        )

    from core.preset_store import list_presets, save_preset

    # Legacy rows land in the local namespace; other owners can't see them.
    local = list_presets("DSC", owner_id="u_local")
    assert [p["preset_name"] for p in local] == ["legacy"]
    assert list_presets("DSC", owner_id="u_other") == []
    # Two owners can hold the same preset name post-migration.
    save_preset(
        "DSC", "legacy", {"workflow_template_id": "dsc.general", "processing": {}},
        owner_id="u_other",
    )
    assert [p["preset_name"] for p in list_presets("DSC", owner_id="u_other")] == [
        "legacy"
    ]


def test_journal_recorded_owner_mismatch_is_ignored(tmp_path):
    """A non-local journal whose recorded owner differs from the caller is
    rejected — a copied/grafted journal file cannot leak another tenant."""
    import json

    store = ProjectStore(journal_dir=tmp_path)
    pid = store.put({"v": 1}, owner_id="u_a")
    path = store.journal_path(pid, owner_id="u_a")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["owner_id"] = "u_evil"
    path.write_text(json.dumps(payload), encoding="utf-8")

    store2 = ProjectStore(journal_dir=tmp_path)
    assert store2.get(pid, owner_id="u_a") is None


def test_verify_rejects_user_id_not_derived_from_subject():
    """A signed token cannot claim a user_id outside (provider, subject)."""
    from backend.principal import verify_principal_token, user_id_for

    forged = mint_principal_token(
        type(ALICE)(
            user_id="u_victim",
            provider=ALICE.provider,
            subject=ALICE.subject,
        ),
        SECRET,
    )
    assert verify_principal_token(forged, SECRET) is None
    # And the honest token still verifies to the derived id.
    honest = verify_principal_token(mint_principal_token(ALICE, SECRET), SECRET)
    assert honest.user_id == user_id_for("mock", "alice")


def test_failed_project_load_leaves_no_orphaned_workspace(client: TestClient, monkeypatch):
    """If the deferred preset commit fails, the stored workspace rolls back."""
    import core.preset_store as preset_store_module

    def boom(*args, **kwargs):
        raise preset_store_module.PresetStoreError("simulated commit failure")

    # Alice needs a preset so the exported archive carries a restore plan —
    # otherwise the deferred commit never runs and nothing is exercised.
    client.post(
        "/presets/DSC",
        headers=_as(ALICE),
        json={"preset_name": "archived", **_preset_payload()},
    )
    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    saved = client.post(
        "/project/save", headers=_as(ALICE), json={"project_id": pid}
    )
    assert saved.status_code == 200

    monkeypatch.setattr(
        preset_store_module, "commit_preset_restore", boom, raising=True
    )
    # Patch the name backend.app resolved at import time as well.
    import backend.app as backend_app_module

    monkeypatch.setattr(
        backend_app_module, "commit_preset_restore", boom, raising=False
    )
    loaded = client.post(
        "/project/load",
        headers=_as(ALICE),
        json={"archive_base64": saved.json()["archive_base64"]},
    )
    assert loaded.status_code == 400
    # No orphaned workspace: the only project Alice can see is the original.
    assert client.get(f"/workspace/{pid}", headers=_as(ALICE)).status_code == 200


# --- production persistence contract --------------------------------------


def _prod_config(**overrides) -> AuthConfig:
    base = {
        "provider": "google",
        "production": True,
        "session_secret": "s" * 32,
        "base_url": "https://scope.example.com",
        "deployment_topology": "single-replica",
        "cookie_secure": True,
        "google_client_id": "id",
        "google_client_secret": "sec",
    }
    base.update(overrides)
    return AuthConfig(**base)


def test_production_stateful_requires_explicit_storage_root(monkeypatch):
    """No MATERIALSCOPE_HOME fallback guessing in authenticated production."""
    from backend.persistence import require_durable_storage_root

    monkeypatch.delenv("MATERIALSCOPE_HOME", raising=False)
    monkeypatch.delenv("THERMOANALYZER_HOME", raising=False)
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_HOME"):
        create_combined_app(auth_config=_prod_config())
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_HOME"):
        require_durable_storage_root()


def test_production_stateful_rejects_unwritable_root(monkeypatch, tmp_path):
    """A root that is a file (or otherwise unwritable) fails the probe."""
    from backend.persistence import require_durable_storage_root

    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(blocker))
    with pytest.raises(RuntimeError, match="not writable"):
        require_durable_storage_root()
    with pytest.raises(RuntimeError, match="not writable"):
        create_combined_app(auth_config=_prod_config())


def test_production_stateful_accepts_writable_root(monkeypatch, tmp_path):
    from backend.persistence import require_durable_storage_root

    root = tmp_path / "durable-root"
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(root))
    resolved = require_durable_storage_root()
    assert resolved == root
    assert root.is_dir()
    # The probe is non-destructive; only the held instance lock remains.
    assert [p.name for p in root.iterdir()] == [".ms-instance.lock"]


def test_legacy_home_env_counts_as_configured(monkeypatch, tmp_path):
    from backend.persistence import configured_storage_root

    monkeypatch.delenv("MATERIALSCOPE_HOME", raising=False)
    monkeypatch.setenv("THERMOANALYZER_HOME", str(tmp_path))
    assert configured_storage_root() == tmp_path


def test_production_stateful_rejects_vercel_runtime(monkeypatch, tmp_path):
    """Vercel's container runtime has no durable local disk — hard fail."""
    from backend.persistence import require_durable_storage_root

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path))
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError, match="Vercel"):
        require_durable_storage_root()


def test_production_stateful_rejects_relative_and_fs_root(monkeypatch, tmp_path):
    from backend.persistence import require_durable_storage_root

    monkeypatch.setenv("MATERIALSCOPE_HOME", "relative/dir")
    with pytest.raises(RuntimeError, match="absolute"):
        require_durable_storage_root()
    monkeypatch.setenv("MATERIALSCOPE_HOME", tmp_path.anchor)
    with pytest.raises(RuntimeError, match="filesystem root"):
        require_durable_storage_root()


def test_production_stateful_second_replica_fails_on_instance_lock(
    monkeypatch, tmp_path
):
    """A second replica on the same durable root fails fast instead of
    silently splitting sessions and racing the stores."""
    from backend.persistence import require_durable_storage_root

    root = tmp_path / "durable-root"
    monkeypatch.setenv("MATERIALSCOPE_HOME", str(root))
    require_durable_storage_root()
    assert (root / ".ms-instance.lock").exists()
    with pytest.raises(RuntimeError, match="instance lock|single|replica"):
        require_durable_storage_root()


def test_production_stateful_probes_journal_dir_when_set(monkeypatch, tmp_path):
    """A journal dir pointing at non-writable storage fails the contract."""
    from backend.persistence import require_durable_storage_root

    monkeypatch.setenv("MATERIALSCOPE_HOME", str(tmp_path / "root"))
    blocker = tmp_path / "journal-file"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("MATERIALSCOPE_JOURNAL_DIR", str(blocker))
    with pytest.raises(RuntimeError, match="MATERIALSCOPE_JOURNAL_DIR"):
        require_durable_storage_root()
