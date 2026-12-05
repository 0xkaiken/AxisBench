"""Open-source workspace entitlements, active project pointers, literature ceilings, and shared labs."""

from __future__ import annotations

import base64
import io

import pytest
from fastapi.testclient import TestClient

from backend.plan_routes import clamp_literature_filters
from backend.plans import CATALOG, LOCAL, OPEN, PlanStore, literature_top_k
from backend.principal import mint_principal_token, principal_for_identity, reset_request_auth, set_request_auth
from dash_app.auth.config import AuthConfig
from dash_app.server import create_combined_app

SECRET = "plans-test-secret"
ALICE = principal_for_identity("mock", "alice", email="alice@example.test", name="Alice")
BOB = principal_for_identity("mock", "bob", email="bob@example.test", name="Bob")
CAROL = principal_for_identity("mock", "carol", email="carol@example.test", name="Carol")


def _as(principal) -> dict[str, str]:
    return {"X-MaterialScope-Principal": mint_principal_token(principal, SECRET)}


@pytest.fixture()
def client() -> TestClient:
    config = AuthConfig(provider="mock", session_secret=SECRET, session_ttl_seconds=3600, cookie_secure=False)
    return TestClient(create_combined_app(auth_config=config))


def _import_dsc(client: TestClient, principal, pid: str, thermal_dataset) -> str:
    csv_bytes = thermal_dataset.data.to_csv(index=False).encode("utf-8")
    resp = client.post(
        "/dataset/import",
        headers=_as(principal),
        json={
            "project_id": pid,
            "file_name": "a.csv",
            "file_base64": base64.b64encode(csv_bytes).decode("ascii"),
            "data_type": "DSC",
            "metadata": dict(thermal_dataset.metadata or {}),
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["dataset"]["key"]


def _run(client: TestClient, principal, pid: str, key: str):
    return client.post(
        "/analysis/run",
        headers=_as(principal),
        json={"project_id": pid, "dataset_key": key, "analysis_type": "DSC", "workflow_template_id": "dsc.general"},
    )


# --- open entitlements and workspace access -----------------------------------


def test_signed_in_user_has_unlimited_open_entitlements(client: TestClient):
    body = client.get("/account/plan", headers=_as(ALICE)).json()
    assert body["plan"] == OPEN
    assert body["can_create_lab"] is True
    ent = body["entitlements"]
    assert ent["monthly_analyses"] is None
    assert ent["daily_analyses"] is None
    assert ent["max_active_projects"] is None
    assert ent["literature_customizable"] is True
    assert ent["llm_reporting"] is True
    assert ent["lab_workspace"] is True
    assert ent["lab_branding"] is True


def test_local_namespace_is_unlimited():
    body = TestClient(create_combined_app()).get("/account/plan").json()
    assert body["plan"] == LOCAL
    assert body["can_create_lab"] is False
    assert body["entitlements"]["monthly_analyses"] is None
    assert body["entitlements"]["daily_analyses"] is None


def test_multiple_projects_remain_editable_and_active_pointer_switches(client: TestClient, thermal_dataset):
    first = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    key = _import_dsc(client, ALICE, first, thermal_dataset)
    second = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]

    listed = client.get("/workspaces", headers=_as(ALICE)).json()
    assert listed["limited"] is False
    assert listed["active_project_id"] == second
    flags = {item["project_id"]: item["read_only"] for item in listed["projects"]}
    assert flags == {first: False, second: False}

    # Older projects stay writable without any plan gate.
    assert _run(client, ALICE, first, key).status_code == 200
    assert client.post(f"/workspace/{first}/activate", headers=_as(ALICE)).status_code == 200
    assert client.get("/workspaces", headers=_as(ALICE)).json()["active_project_id"] == first

    # Newer project stays writable as well.
    key2 = _import_dsc(client, ALICE, second, thermal_dataset)
    assert _run(client, ALICE, second, key2).status_code == 200


def test_other_users_cannot_activate_my_project(client: TestClient):
    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    assert client.post(f"/workspace/{pid}/activate", headers=_as(BOB)).status_code == 404


# --- literature ceilings ------------------------------------------------------


def test_literature_top_k_default_and_ceiling():
    assert literature_top_k(CATALOG[OPEN], None) == 5
    assert literature_top_k(CATALOG[OPEN], 0) == 5
    assert literature_top_k(CATALOG[OPEN], 20) == 20
    assert literature_top_k(CATALOG[OPEN], 99) == 25


def test_clamp_literature_filters_preserves_custom_filters_and_caps_top_k():
    token = set_request_auth(ALICE, SECRET)
    try:
        out = clamp_literature_filters({"top_k": 12, "year_from": 2015, "open_access_only": True})
        capped = clamp_literature_filters({"top_k": 99, "year_from": 2015})
    finally:
        reset_request_auth(token)
    assert out == {"top_k": 12, "year_from": 2015, "open_access_only": True}
    assert capped == {"top_k": 25, "year_from": 2015}


# --- shared lab workspaces ----------------------------------------------------


def _lab_for_alice(client: TestClient) -> dict:
    resp = client.post("/lab", headers=_as(ALICE), json={"name": "Polymer Lab"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_members_share_lab_projects_and_outsiders_cannot(client: TestClient):
    lab = _lab_for_alice(client)
    assert lab["role"] == "owner"
    assert client.post("/lab/members", headers=_as(ALICE), json={"email": "bob@example.test"}).status_code == 200

    bob_plan = client.get("/account/plan", headers=_as(BOB)).json()
    assert bob_plan["plan"] == OPEN
    assert bob_plan["lab"]["role"] == "member"
    assert bob_plan["can_create_lab"] is False

    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    assert client.get(f"/workspace/{pid}", headers=_as(BOB)).status_code == 404
    shared = client.post(f"/workspace/{pid}/share-to-lab", headers=_as(ALICE))
    assert shared.status_code == 200, shared.text

    assert client.get(f"/workspace/{pid}", headers=_as(BOB)).status_code == 200
    assert client.get(f"/workspace/{pid}", headers=_as(ALICE)).status_code == 200
    assert client.get(f"/workspace/{pid}", headers=_as(CAROL)).status_code == 404
    listed = client.get("/lab/projects", headers=_as(BOB)).json()["projects"]
    assert [item["project_id"] for item in listed] == [pid]
    assert listed[0]["shared_by"] == "Alice"

    # Removing a member revokes access immediately.
    assert client.delete("/lab/members/bob@example.test", headers=_as(ALICE)).status_code == 200
    assert client.get(f"/workspace/{pid}", headers=_as(BOB)).status_code == 404


def test_only_the_owner_manages_the_lab(client: TestClient):
    _lab_for_alice(client)
    client.post("/lab/members", headers=_as(ALICE), json={"email": "bob@example.test"})
    assert client.post("/lab/members", headers=_as(BOB), json={"email": "carol@example.test"}).status_code == 403
    assert client.put("/lab", headers=_as(BOB), json={"name": "Hijacked"}).status_code == 403
    renamed = client.put("/lab", headers=_as(ALICE), json={"name": "Thermal Lab"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Thermal Lab"


def test_lab_branding_reaches_the_docx_report(client: TestClient, thermal_dataset):
    from docx import Document

    _lab_for_alice(client)
    branded = client.put(
        "/lab/branding",
        headers=_as(ALICE),
        json={"lab_name": "Polymer Lab", "institution": "Example University", "accent_color": "#1f4fd3",
              "footer_text": "Internal use only"},
    )
    assert branded.status_code == 200, branded.text
    bad = client.put("/lab/branding", headers=_as(ALICE), json={"accent_color": "blue"})
    assert bad.status_code == 400

    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    key = _import_dsc(client, ALICE, pid, thermal_dataset)
    result_id = _run(client, ALICE, pid, key).json()["result_id"]
    resp = client.post(
        f"/workspace/{pid}/exports/report-docx",
        headers=_as(ALICE),
        json={"selected_result_ids": [result_id], "include_figures": False},
    )
    assert resp.status_code == 200, resp.text
    doc = Document(io.BytesIO(base64.b64decode(resp.json()["artifact_base64"])))
    header_text = " ".join(p.text for p in doc.sections[0].header.paragraphs)
    footer_text = " ".join(p.text for p in doc.sections[0].footer.paragraphs)
    assert "Polymer Lab" in header_text and "Example University" in header_text
    assert "Internal use only" in footer_text


def test_lab_branding_pdf_report_renders(client: TestClient, thermal_dataset):
    _lab_for_alice(client)
    client.put("/lab/branding", headers=_as(ALICE), json={"institution": "Example University"})
    pid = client.post("/workspace/new", headers=_as(ALICE)).json()["project_id"]
    key = _import_dsc(client, ALICE, pid, thermal_dataset)
    result_id = _run(client, ALICE, pid, key).json()["result_id"]
    resp = client.post(
        f"/workspace/{pid}/exports/report-pdf",
        headers=_as(ALICE),
        json={"selected_result_ids": [result_id], "include_figures": False},
    )
    assert resp.status_code == 200, resp.text
    pdf = base64.b64decode(resp.json()["artifact_base64"])
    assert pdf.startswith(b"%PDF") and b"Polymer Lab" in pdf


def test_reports_carry_no_product_watermark_and_honor_date_format(client: TestClient, thermal_dataset):
    """Open-source reports omit product watermarks and format dates in the account's time zone."""
    import re
    import zipfile
    from datetime import datetime
    from zoneinfo import ZoneInfo

    pypdf = pytest.importorskip("pypdf")

    def report_texts(principal, **options) -> tuple[str, str]:
        pid = client.post("/workspace/new", headers=_as(principal)).json()["project_id"]
        key = _import_dsc(client, principal, pid, thermal_dataset)
        result_id = _run(client, principal, pid, key).json()["result_id"]
        body = {"selected_result_ids": [result_id], "include_figures": False, **options}
        pdf = client.post(f"/workspace/{pid}/exports/report-pdf", headers=_as(principal), json=body)
        docx = client.post(f"/workspace/{pid}/exports/report-docx", headers=_as(principal), json=body)
        assert pdf.status_code == 200 and docx.status_code == 200, (pdf.text, docx.text)
        reader = pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf.json()["artifact_base64"])))
        pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
        pdf_text += f"\n{(reader.metadata or {}).get('/Author') or ''}"
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(docx.json()["artifact_base64"]))) as archive:
            docx_text = " ".join(
                " ".join(re.findall(r">([^<]+)<", archive.read(name).decode("utf-8")))
                for name in archive.namelist()
                if name.endswith(".xml")
            )
        return pdf_text, docx_text

    assert client.put("/account/timezone", headers=_as(CAROL), json={"timezone": "Pacific/Kiritimati"}).status_code == 200
    days = {datetime.now(ZoneInfo("Pacific/Kiritimati")).strftime("%m/%d/%Y")}
    pdf_text, docx_text = report_texts(CAROL, date_format="mdy")
    days.add(datetime.now(ZoneInfo("Pacific/Kiritimati")).strftime("%m/%d/%Y"))
    assert "AxisBench" not in pdf_text and "AxisBench" not in docx_text
    assert "Scientific Report" in pdf_text and "Professional Report" in docx_text
    assert any(day in pdf_text for day in days) and any(f"Date: {day}" in docx_text for day in days)
    title_block = pdf_text.split("Abstract")[0]
    assert "UTC" not in title_block and "version" not in title_block.lower()
    assert not re.search(r"\d{2}:\d{2}:\d{2}", title_block)

    _lab_for_alice(client)
    lab_pdf, lab_docx = report_texts(ALICE)
    assert "AxisBench" not in lab_pdf and "AxisBench" not in lab_docx
    assert "Prepared by Polymer Lab" in lab_pdf and "Prepared by Polymer Lab" in lab_docx


def test_store_sanity_check_rejects_blank_lab_name(tmp_path):
    store = PlanStore(tmp_path / "plans.db")
    with pytest.raises(Exception, match="name"):
        store.create_lab("u_1", "u1@example.test", "   ")
