"""Catalog enrichment from other records of the same RRUFF sample.

Ways it could fail:
- a formula is copied although the sample's RRUFF records disagree on it;
- a ``R123456``-looking id of another provider (COD, ROD, a hash) is read as a RRUFF sample;
- a record's own formula is overwritten;
- an ambiguous abbreviation (``Pes``) or a copolymer (ABS) gets a name or formula, or a RRUFF
  name replaces a different name;
- a species formula is used although RRUFF records of the species disagree;
- the in-place tool changes files on a dry run, reorders lines, breaks ``array_index`` or the
  arrays, leaves a partial file behind, or changes something again on a second run;
- publish misses the formula when only some modalities are published.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import numpy as np

from core.hosted_library import HostedLibraryCatalog, build_hosted_manifest, write_hosted_dataset
from tools.enrich_hosted_library import enrich_hosted_library
from tools.ingest_rruff import main as ingest_rruff_main
from tools.library_ingest.enrich import (
    FORMULA_SOURCE_POLYMER,
    FORMULA_SOURCE_RRUFF_SAMPLE,
    FORMULA_SOURCE_RRUFF_SPECIES,
    clean_candidate_name,
    enrich_entry,
    entry_rruff_sample,
    rruff_index,
)
from tools.publish_hosted_library import main as publish_hosted_main

RRUFF_ROOT = Path(__file__).resolve().parent / "fixtures" / "reference_library_ingest" / "rruff"


def _rruff(source_id, *, formula=None, name="Calcite"):
    entry = {"provider": "RRUFF", "source_id": source_id, "candidate_name": name}
    if formula:
        entry["formula"] = formula
    return entry


def test_formula_is_copied_only_when_the_sample_agrees():
    samples = rruff_index(
        [
            _rruff("R040070-1", formula="Ca(CO3)"),
            _rruff("R040070-2", formula="Ca(CO3)"),
            _rruff("R050001-1", formula="Fe2O3", name="Hematite"),
            _rruff("R050001-3", formula="Fe3O4", name="Hematite"),
        ]
    )
    calcite = _rruff("R040070-9")
    disputed = _rruff("R050001-9", name="Hematite")

    assert enrich_entry(calcite, index=samples) == ["formula"]
    assert calcite["formula"] == "Ca(CO3)"
    assert calcite["formula_source"] == FORMULA_SOURCE_RRUFF_SAMPLE
    assert enrich_entry(disputed, index=samples) == []
    assert "formula" not in disputed


def test_only_rruff_records_and_rruff_urls_name_a_sample():
    assert entry_rruff_sample({"provider": "RRUFF", "source_id": "R040070-1"}) == "R040070"
    assert entry_rruff_sample({"provider": "OpenSpecy", "source_id": "ab12", "source_url": "rruff.info/r040070"}) == "R040070"
    assert entry_rruff_sample({"provider": "COD", "source_id": "R040070", "source_url": "https://cod.example/R040070"}) is None
    assert entry_rruff_sample({"provider": "OpenSpecy", "source_id": "r040070", "source_url": ""}) is None


def test_own_formula_is_never_overwritten():
    samples = rruff_index([_rruff("R040070-1", formula="Ca(CO3)")])
    entry = {"provider": "OpenSpecy", "source_url": "rruff.info/r040070", "formula": "CaCO3", "candidate_name": "Calcite"}
    assert enrich_entry(entry, index=samples) == []
    assert entry["formula"] == "CaCO3"


def test_names_are_cleaned_conservatively():
    assert clean_candidate_name("Aegirine__r040054__raman__514__0__unoriented") == "Aegirine"
    assert clean_candidate_name("Clinoptiloliteca", rruff_name="Clinoptilolite-Ca") == "Clinoptilolite-Ca"
    assert clean_candidate_name("Calcite", rruff_name="Aragonite") == "Calcite"
    assert clean_candidate_name("Pp") == "Polypropylene (PP)"
    assert clean_candidate_name("Pes") == "Pes"
    assert clean_candidate_name("Tin") == "Tin"

    entry = {"provider": "OpenSpecy", "candidate_name": "Pp"}
    assert enrich_entry(entry, index=rruff_index([])) == ["formula", "candidate_name"]
    assert entry["source_candidate_name"] == "Pp"
    # Only OpenSpecy names are rewritten; other providers keep theirs.
    rruff_entry = {"provider": "RRUFF", "candidate_name": "Pp"}
    assert enrich_entry(rruff_entry, index=rruff_index([])) == ["formula"]
    assert rruff_entry["candidate_name"] == "Pp"


def _hosted_root(tmp_path: Path) -> Path:
    root = tmp_path / "hosted"
    axis = np.linspace(100.0, 1200.0, 40)
    raman = [
        {**_rruff("R040070-1", formula="Ca(CO3)"), "candidate_id": "rruff_raman_1", "axis": axis.tolist(), "signal": np.sin(axis).tolist()},
    ]
    openspecy = [
        {
            "candidate_id": f"openspecy_raman_{index}",
            "candidate_name": name,
            "provider": "OpenSpecy",
            "source_id": f"{index:032x}",
            "source_url": url,
            "axis": axis.tolist(),
            "signal": np.cos(axis * (index + 1)).tolist(),
        }
        for index, (name, url) in enumerate(
            [("Calcite__r040070__raman__532", "rruff.info/r040070"), ("Pp", ""), ("Gypsum", "rruff.info/r999999")]
        )
    ]
    xrd = [
        {**_rruff("R040070-1"), "candidate_id": "rruff_xrd_1", "peaks": [{"position": 29.4, "intensity": 1.0}]},
        {**_rruff("R000002-9", name="Quartz"), "candidate_id": "rruff_xrd_2", "peaks": [{"position": 26.6, "intensity": 1.0}]},
    ]
    datasets = []
    for modality, provider, entries in (("RAMAN", "rruff", raman), ("RAMAN", "openspecy", openspecy), ("XRD", "rruff", xrd)):
        path = f"datasets/{modality.lower()}/{provider}/1"
        meta = write_hosted_dataset(
            output_dir=root / path,
            dataset_metadata={"dataset_id": f"{provider}_{modality.lower()}_1", "provider_id": provider, "provider": provider, "modality": modality, "dataset_version": "1"},
            entries=entries,
        )
        datasets.append({**meta, "path": path, "active": True})
    (root / "manifest.json").write_text(json.dumps(build_hosted_manifest(generated_at="", datasets=datasets)), encoding="utf-8")
    return root


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_enrich_tool_rewrites_entries_only_and_is_idempotent(tmp_path):
    root = _hosted_root(tmp_path)
    before = _snapshot(root)
    signals_before = {row["candidate_id"]: row["signal"].copy() for row in HostedLibraryCatalog(root).load_entries("RAMAN")}

    dry = enrich_hosted_library(root)
    assert _snapshot(root) == before
    report = enrich_hosted_library(root, write=True)
    assert [item["formulas_added"] for item in report["datasets"]] == [item["formulas_added"] for item in dry["datasets"]]

    after = _snapshot(root)
    changed = {name for name in after if after[name] != before.get(name)}
    assert changed == {
        str(Path("datasets/raman/openspecy/1/entries.jsonl")),
        str(Path("datasets/xrd/rruff/1/entries.jsonl")),
    }
    assert not list(root.rglob("*.part"))

    catalog = HostedLibraryCatalog(root)
    raman = {row["candidate_id"]: row for row in catalog.load_entries("RAMAN")}
    assert raman["openspecy_raman_0"]["candidate_name"] == "Calcite"
    assert raman["openspecy_raman_0"]["formula"] == "Ca(CO3)"
    assert raman["openspecy_raman_1"]["candidate_name"] == "Polypropylene (PP)"
    assert "formula" not in raman["openspecy_raman_2"]
    for candidate_id, signal in signals_before.items():
        assert np.array_equal(raman[candidate_id]["signal"], signal)
    xrd = {row["candidate_id"]: row for row in catalog.load_entries("XRD")}
    assert xrd["rruff_xrd_1"]["formula"] == "Ca(CO3)"
    assert "formula" not in xrd["rruff_xrd_2"]

    enrich_hosted_library(root, write=True)
    assert _snapshot(root) == after


def test_publish_fills_xrd_formula_even_when_only_xrd_is_published(tmp_path):
    source = tmp_path / "rruff_src"
    shutil.copytree(RRUFF_ROOT, source)
    quartz_dif = next(source.glob("Quartz__*DIF*"))
    calcite_dif = source / "Calcite__R000001-1__Powder__DIF_File__00000000000000000000000000a5.txt"
    calcite_dif.write_text(quartz_dif.read_text(encoding="utf-8").replace("Quartz", "Calcite", 1), encoding="utf-8")
    archive = tmp_path / "rruff.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for path in sorted(source.glob("*.txt")):
            handle.write(path, arcname=path.name)
    normalized = tmp_path / "normalized"
    ingest_rruff_main(
        [
            "--archive", str(archive), "--output-root", str(normalized), "--job-state-root", str(tmp_path / "jobs"),
            "--generated-at", "2026-09-28T00:00:00Z", "--provider-dataset-version", "2026.09.fixture",
        ]
    )
    hosted = tmp_path / "hosted"
    publish_hosted_main(
        [
            "--normalized-root", str(normalized), "--output-root", str(hosted),
            "--job-state-root", str(tmp_path / "jobs"), "--analysis-type", "XRD",
        ]
    )

    rows = {row["candidate_name"]: row for row in HostedLibraryCatalog(hosted).load_entries("XRD")}
    assert rows["Calcite"]["formula"] == "Ca(CO3)"
    assert rows["Calcite"]["formula_source"] == FORMULA_SOURCE_RRUFF_SAMPLE
    assert "formula" not in rows["Quartz"]


def test_species_and_polymer_formulas_say_where_they_came_from():
    index = rruff_index(
        [
            _rruff("R040070-1", formula="Ca(CO3)"),
            _rruff("R050001-1", formula="C", name="Graphite"),
            _rruff("R060001-1", formula="Fe2O3", name="Hematite"),
            _rruff("R060002-1", formula="Fe3O4", name="Hematite"),
            _rruff("R070001-1", formula="Y(NbTi)O6", name="Euxenite-(Y)"),
        ]
    )
    graphite = {"provider": "OpenSpecy", "candidate_name": "Graphite", "source_url": ""}
    euxenite = {"provider": "OpenSpecy", "candidate_name": "Euxenite-(y)"}
    hematite = {"provider": "OpenSpecy", "candidate_name": "Hematite"}
    pp = {"provider": "OpenSpecy", "candidate_name": "(03) pp"}
    abs_ = {"provider": "OpenSpecy", "candidate_name": "Abs"}
    pes = {"provider": "OpenSpecy", "candidate_name": "Pes"}

    assert enrich_entry(graphite, index=index) == ["formula"]
    assert (graphite["formula"], graphite["formula_source"]) == ("C", FORMULA_SOURCE_RRUFF_SPECIES)
    assert enrich_entry(euxenite, index=index) == ["formula", "candidate_name"]
    assert euxenite["candidate_name"] == "Euxenite-(Y)"
    assert enrich_entry(hematite, index=index) == []
    assert enrich_entry(pp, index=index) == ["formula", "candidate_name"]
    assert (pp["candidate_name"], pp["formula"], pp["formula_source"]) == ("Polypropylene (PP)", "(C3H6)n", FORMULA_SOURCE_POLYMER)
    assert enrich_entry(abs_, index=index) == ["candidate_name"]
    assert "formula" not in abs_
    assert enrich_entry(pes, index=index) == []


def test_filled_formulas_never_feed_the_next_run():
    entries = [
        _rruff("R050001-1", name="Andradite"),
        _rruff("R050001-2", name="Andradite"),
        _rruff("R060001-1", formula="Ca3Fe3+2(SiO4)3", name="Andradite"),
    ]
    first = rruff_index(entries)
    for entry in entries:
        enrich_entry(entry, index=first)
    assert [entry.get("formula_source") for entry in entries[:2]] == [FORMULA_SOURCE_RRUFF_SPECIES] * 2

    second = rruff_index(entries)
    assert second.samples.get("R050001") is None or second.samples["R050001"].formula is None
    snapshot = [dict(entry) for entry in entries]
    for entry in entries:
        assert enrich_entry(entry, index=second) == []
    assert entries == snapshot
