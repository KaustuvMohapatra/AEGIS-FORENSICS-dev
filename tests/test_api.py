import hashlib

from conftest import make_png


def post_analyze(client, data=None, files=None, **form):
    payload = {"module_type": "damage", "officer_name": "Off. T", "case_num": "CAS-9", **form}
    return client.post("/analyze", data=payload,
                       files=files or {"file": ("e.png", data or make_png(), "image/png")})


def test_analyze_seals_a_chained_record(client):
    png = make_png()
    r = post_analyze(client, png, client_hash=hashlib.sha256(png).hexdigest(), badge="OD-7", gps_lat="-33.86", gps_lng="151.2")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transit_verified"] is True
    assert body["prediction"] == "00-damage"
    assert body["file_path"].endswith(f"/uploads/{hashlib.sha256(png).hexdigest()}.png")

    row = client.get("/get-ledger").json()[0]
    assert (row["badge"], row["gps_lat"], row["gps_lng"]) == ("OD-7", -33.86, 151.2)
    assert row["row_hash"] == body["row_hash"]
    assert row["timestamp"].endswith("+00:00")
    assert client.get("/verify-chain").json()["valid"] is True


def test_client_hash_mismatch_is_rejected_and_nothing_recorded(client):
    r = post_analyze(client, client_hash="0" * 64)
    assert r.status_code == 422
    assert "transit" in r.json()["detail"].lower()
    assert client.get("/get-ledger").json() == []


def test_non_image_upload_is_rejected(client, app_module):
    import os
    r = post_analyze(client, files={"file": ("evil.html", b"<script>alert(1)</script>", "text/html")})
    assert r.status_code == 415
    assert os.listdir(app_module.UPLOAD_DIR) == []


def test_stored_extension_comes_from_decoded_format_not_filename(client):
    png = make_png()
    r = post_analyze(client, files={"file": ("photo.html", png, "image/png")})
    assert r.status_code == 200
    assert r.json()["file_path"].endswith(".png")
    served = client.get("/uploads/" + r.json()["file_path"].rsplit("/", 1)[1])
    assert served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"


def test_oversized_upload_is_rejected(client):
    r = post_analyze(client, files={"file": ("big.png", b"\0" * (1024 * 1024 + 1), "image/png")})
    assert r.status_code == 413


def test_offline_model_returns_503_without_saving(client, app_module):
    app_module.MODELS["damage"]["model"] = None
    assert post_analyze(client).status_code == 503
    assert client.get("/get-ledger").json() == []


def test_invalid_gps_rejected(client):
    assert post_analyze(client, gps_lat="95", gps_lng="10").status_code == 422
    assert post_analyze(client, gps_lat="10").status_code == 422


def test_integrity_check_detects_file_tampering(client, app_module):
    import os
    body = post_analyze(client).json()
    ok = client.post("/verify-evidence-integrity", data={"evidence_id": body["ledger_id"]}).json()
    assert ok["result"] == "INTACT"

    path = os.path.join(app_module.UPLOAD_DIR, body["file_path"].rsplit("/", 1)[1])
    with open(path, "ab") as f:
        f.write(b"tamper")
    bad = client.post("/verify-evidence-integrity", data={"evidence_id": body["ledger_id"]}).json()
    assert bad["result"] == "TAMPERED" and bad["flagged"] is True


def test_integrity_check_detects_ledger_hash_rewrite(client, app_module):
    """Attacker edits the file AND rewrites its stored hash to match: the row seal catches it."""
    import os
    body = post_analyze(client).json()
    path = os.path.join(app_module.UPLOAD_DIR, body["file_path"].rsplit("/", 1)[1])
    with open(path, "ab") as f:
        f.write(b"tamper")
    with open(path, "rb") as f:
        forged = hashlib.sha256(f.read()).hexdigest()
    conn = app_module.get_db()
    conn.execute("UPDATE evidence_ledger SET sha256_hash = ? WHERE id = ?", (forged, body["ledger_id"]))
    conn.close()

    res = client.post("/verify-evidence-integrity", data={"evidence_id": body["ledger_id"]}).json()
    assert res["result"] == "TAMPERED"
    assert res["ledger_record_intact"] is False
    chain = client.get("/verify-chain").json()
    assert chain["valid"] is False and chain["first_broken_id"] == body["ledger_id"]


def test_case_integrity_reports_missing_files(client, app_module):
    import os
    body = post_analyze(client).json()
    post_analyze(client, make_png((1, 2, 3)))
    os.remove(os.path.join(app_module.UPLOAD_DIR, body["file_path"].rsplit("/", 1)[1]))
    rep = client.post("/verify-case-integrity", data={"case_num": "CAS-9"}).json()
    assert (rep["total"], rep["intact"], rep["missing"], rep["all_clear"]) == (2, 1, 1, False)


def test_reupload_never_overwrites_existing_evidence_file(client, app_module):
    import os
    png = make_png()
    body = post_analyze(client, png).json()
    path = os.path.join(app_module.UPLOAD_DIR, body["file_path"].rsplit("/", 1)[1])
    with open(path, "ab") as f:
        f.write(b"tamper")
    post_analyze(client, png)                    # same bytes again
    with open(path, "rb") as f:
        assert f.read().endswith(b"tamper")      # tampering stays visible


def test_suspect_name_path_traversal_rejected(client):
    files = {"file": ("p.png", make_png(), "image/png")}
    r = client.post("/verify-suspect", data={"suspect_name": "../../etc/passwd"}, files=files)
    assert r.status_code == 400
    r = client.post("/verify-suspect", data={"suspect_name": "Nobody"}, files=files)
    assert r.status_code == 404 and "Available" not in r.json()["detail"]


def test_verify_suspect_records_unverified_integrity(client, app_module):
    import os
    with open(os.path.join(app_module.SUSPECT_DB_DIR, "John_Doe.png"), "wb") as f:
        f.write(make_png((9, 9, 9)))
    r = client.post("/verify-suspect", data={"suspect_name": "John_Doe"},
                    files={"file": ("p.png", make_png(), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "VERIFIED"
    row = client.get("/get-ledger").json()[0]
    assert row["integrity"] == "unverified" and row["module_used"] == "Suspect Verification"
    assert client.get("/verify-chain").json()["valid"] is True


def test_truncated_image_rejected_before_inference(client):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 120, 200)).save(buf, format="JPEG")
    truncated = buf.getvalue()[: len(buf.getvalue()) // 2]
    r = post_analyze(client, files={"file": ("cut.jpg", truncated, "image/jpeg")})
    assert r.status_code == 415
    assert client.get("/get-ledger").json() == []


def test_repo_placeholder_jpeg_rejected(client):
    """The 334-byte 1x1 stubs in test_images/ have headers but no decodable data."""
    with open("test_images/crashed_sedan.jpg", "rb") as f:
        stub = f.read()
    r = post_analyze(client, files={"file": ("crashed_sedan.jpg", stub, "image/jpeg")})
    assert r.status_code == 415


def test_health_reports_loaded_models(client, app_module):
    assert client.get("/health").json() == {"status": "ok", "models": {k: True for k in app_module.MODELS}}
    app_module.MODELS["ballistics"]["model"] = None
    body = client.get("/health").json()
    assert body["status"] == "degraded" and body["models"]["ballistics"] is False
