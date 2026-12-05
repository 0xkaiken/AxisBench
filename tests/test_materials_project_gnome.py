"""Materials Project ingest never requests GNoME structures (non-commercial license)."""

from __future__ import annotations

import sys
import types

import pytest

from tools.library_ingest.providers import fetch_all_materials_project_records, fetch_materials_project_records


@pytest.fixture
def search_calls(monkeypatch):
    calls: list[dict] = []

    class _Summary:
        def search(self, **kwargs):
            calls.append(kwargs)
            return []

    class _MPRester:
        def __init__(self, api_key):
            self.materials = types.SimpleNamespace(summary=_Summary())

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    client_module = types.ModuleType("mp_api.client")
    client_module.MPRester = _MPRester
    monkeypatch.setitem(sys.modules, "mp_api", types.ModuleType("mp_api"))
    monkeypatch.setitem(sys.modules, "mp_api.client", client_module)
    return calls


def test_bulk_fetch_excludes_gnome(search_calls):
    fetch_all_materials_project_records(api_key="key")
    assert search_calls and all(call["include_gnome"] is False for call in search_calls)


def test_fetch_by_id_excludes_gnome(search_calls):
    fetch_materials_project_records(api_key="key", material_ids=["mp-149"])
    assert search_calls and all(call["include_gnome"] is False for call in search_calls)
