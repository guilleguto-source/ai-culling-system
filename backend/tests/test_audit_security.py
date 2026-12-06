import os
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_s1_security_cors_and_origin():
    # Origen no permitido debe ser rechazado
    response = client.get("/health", headers={"origin": "https://evil.com"})
    assert response.status_code == 403
    assert "Origen no permitido" in response.json()["detail"]

    # Origen local debe ser permitido
    response = client.get("/health", headers={"origin": "http://localhost:5173"})
    assert response.status_code == 200

    # Bypass por prefijo (localhost.evil.com) debe ser rechazado
    res_prefix_bypass = client.get("/health", headers={"origin": "http://localhost.evil.com"})
    assert res_prefix_bypass.status_code == 403


def test_s1_preflight_options_with_token(monkeypatch):
    monkeypatch.setenv("GUTOFLOW_API_TOKEN", "supersecret123")
    res_opt = client.options(
        "/status",
        headers={
            "origin": "http://localhost:5173",
            "access-control-request-method": "GET",
            "access-control-request-headers": "x-api-token",
        },
    )
    assert res_opt.status_code == 200
    assert res_opt.headers.get("access-control-allow-origin") == "http://localhost:5173"

def test_s1_api_token_verification(monkeypatch):
    monkeypatch.setenv("GUTOFLOW_API_TOKEN", "supersecret123")
    
    # Sin token -> 401
    res_no_token = client.get("/status")
    assert res_no_token.status_code == 401

    # Con token erróneo -> 401
    res_bad_token = client.get("/status", headers={"x-api-token": "wrongtoken"})
    assert res_bad_token.status_code == 401

    # Con token válido por header -> 200
    res_ok_hdr = client.get("/status", headers={"x-api-token": "supersecret123"})
    assert res_ok_hdr.status_code == 200

    # Con token válido por query param -> 200
    res_ok_qry = client.get("/status?token=supersecret123")
    assert res_ok_qry.status_code == 200

def test_s2_cache_clear_path_traversal():
    # Intento de path traversal con secuencia ..
    payload = {"directory": "", "db_hash": "../../../Windows/System32"}
    response = client.post("/cache/clear", json=payload)
    assert response.status_code == 400
    assert "Hash de base de datos inválido" in response.json()["detail"]

    # Intento de path traversal con ruta absoluta
    payload2 = {"directory": "", "db_hash": "C:\\Windows\\System32"}
    response2 = client.post("/cache/clear", json=payload2)
    assert response2.status_code == 400
    assert "Hash de base de datos inválido" in response2.json()["detail"]

def test_b2_relight_faces_without_face_regions():
    """Verifica que relight_faces no lance NameError (has_faces) cuando face_regions no existe."""
    from core.job_manager import job_manager
    job_manager.reset()
    fake_results = [{
        "path": "test.jpg",
        "label": "selected",
        "face_bboxes": [[100, 100, 200, 200]],
    }]
    job_manager.set_results(fake_results)

    try:
        response = client.post("/advanced/relight_faces", json={"image_paths": ["test.jpg"], "intensity": 1.0})
        assert response.status_code in (200, 400, 500)
        if response.status_code == 500:
            assert "NameError" not in response.text
    finally:
        job_manager.reset()

def test_b3_decision_dynamic_dimensions():
    """Verifica que decision.py use las dimensiones reales del registro y no 4000x3000 fijo."""
    from services.ingester import ImageRecord
    from services.analysis import PhotoAnalysis
    from services.clustering import ImageCluster
    from services.decision import apply_decision_logic

    record = ImageRecord(
        path="vertical.jpg",
        filename="vertical.jpg",
        is_raw=False,
        width=3000,
        height=4500,  # Vertical
    )
    analysis = PhotoAnalysis(
        index=0,
        path="vertical.jpg",
        face_bboxes=[[300, 450, 600, 900]],
    )
    clusters = [ImageCluster(cluster_id=0, representative_index=0, image_indices=[0], scene_type="portrait")]
    rep_scores = {0: 0.9}
    trash_flags = [False]
    prefs = {"selectivity_target": "standard"}
    settings = {"ratings_mapping": {}}
    develop_by_idx = {}

    results, _, _, _ = apply_decision_logic(
        records=[record],
        analyses=[analysis],
        clusters=clusters,
        rep_scores=rep_scores,
        trash_flags=trash_flags,
        prefs=prefs,
        settings=settings,
        develop_by_idx=develop_by_idx,
    )
    res = results[0]

    assert res["image_dims"] == (3000, 4500)
    region = res["face_regions"][0]
    # x = (300 + 300) / 3000 = 0.2
    assert pytest.approx(region["x"], 0.01) == 0.2
    # y = (450 + 450) / 4500 = 0.2
    assert pytest.approx(region["y"], 0.01) == 0.2
