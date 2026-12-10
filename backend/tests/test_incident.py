"""Bantuan insiden: pohon keputusan lokal, tanpa internet dan tanpa AI."""

import pytest
from pydantic import ValidationError

from cekdulu.incident import REFS, SCENARIOS, S, incident_plan, scenario_list


def step_ids(plan):
    return [step["id"] for group in plan["groups"] for step in group["steps"]]


def ref_urls(plan):
    return [ref["url"] for group in plan["groups"] for step in group["steps"] for ref in step["refs"]]


def test_tanpa_pilihan_tidak_ada_langkah():
    plan = incident_plan([])
    assert plan["groups"] == [] and plan["urgency"] is None and plan["selected"] == []


def test_transfer_mendesak_dan_bank_paling_awal():
    plan = incident_plan(["transfer"])
    assert plan["urgency"] == "tinggi"
    assert plan["groups"][0]["when"] == "sekarang"
    assert step_ids(plan)[0] == "bank"
    assert "https://iasc.ojk.go.id" in ref_urls(plan)
    assert "https://cekrekening.id" in ref_urls(plan)


def test_langkah_digabung_tanpa_duplikat_dan_urut_waktu():
    plan = incident_plan(["otp", "transfer"])
    ids = step_ids(plan)
    assert len(ids) == len(set(ids))
    order = {"sekarang": 0, "hari_ini": 1, "berikutnya": 2}
    assert [order[group["when"]] for group in plan["groups"]] == [0, 1, 2]
    assert plan["selected"] == ["transfer", "otp"]      # urutan katalog, bukan urutan klik


def test_kejadian_tak_dikenal_diabaikan():
    plan = incident_plan(["hapus-semua", "clicked"])
    assert plan["selected"] == ["clicked"]
    assert plan["urgency"] == "rendah"
    assert "report_number" in step_ids(plan)


def test_tingkat_urgensi():
    assert incident_plan(["login"])["urgency"] == "sedang"
    assert incident_plan(["identity"])["urgency"] == "sedang"
    assert incident_plan(["clicked", "apk"])["urgency"] == "tinggi"
    assert incident_plan(["account"])["urgency"] == "tinggi"


def test_apk_memutus_internet_sebelum_menghapus():
    ids = step_ids(incident_plan(["apk"]))
    assert ids.index("offline") < ids.index("uninstall")


def test_isolasi_perangkat_didahulukan_pada_insiden_campuran():
    ids = step_ids(incident_plan(["transfer", "apk"]))
    assert ids.index("offline") < ids.index("bank")


def test_semua_langkah_dan_rujukan_terdefinisi():
    for label, steps in SCENARIOS.values():
        assert label and steps
        assert all(step_id in S for step_id in steps)
    for step in S.values():
        assert all(ref in REFS for ref in step.refs)
    for _, url in REFS.values():
        assert url.startswith("https://")


def test_daftar_skenario_untuk_ui():
    assert [item["id"] for item in scenario_list()] == list(SCENARIOS)


def test_api_membatasi_pilihan():
    from api import IncidentRequest, api_incident_plan, api_incident_scenarios
    assert len(api_incident_scenarios()["scenarios"]) == len(SCENARIOS)
    assert api_incident_plan(IncidentRequest(selected=["apk"]))["urgency"] == "tinggi"
    with pytest.raises(ValidationError):
        IncidentRequest(selected=["clicked"] * 21)
    with pytest.raises(ValidationError):
        IncidentRequest(selected=["x" * 41])
