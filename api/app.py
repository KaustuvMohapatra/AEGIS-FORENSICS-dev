from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import tensorflow as tf
import numpy as np
import hashlib
import os
import re
import threading
from PIL import Image, ExifTags
import io
import cv2
from deepface import DeepFace

from api import ledger
from api.uploads import read_upload, inspect_image, sha256_hex, check_client_hash, store_upload

# ── Paths (overridable for deployment and tests) ───────────────────
BASE_DIR       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR      = os.getenv("AEGIS_MODEL_DIR",   os.path.join(BASE_DIR, "models"))
SUSPECT_DB_DIR = os.getenv("AEGIS_SUSPECT_DIR", os.path.join(BASE_DIR, "suspect_database"))
UPLOAD_DIR     = os.getenv("AEGIS_UPLOAD_DIR",  os.path.join(BASE_DIR, "uploads"))
DB_PATH        = os.getenv("AEGIS_DB_PATH",     os.path.join(BASE_DIR, "ledger.db"))

os.makedirs(UPLOAD_DIR,     exist_ok=True)
os.makedirs(SUSPECT_DB_DIR, exist_ok=True)

# DeepFace's own verification threshold for Facenet + euclidean_l2 is 0.80.
# (0.40 is its *cosine* threshold; using it with L2 distances made /analyze-face
# far stricter than /verify-suspect for the same pair of faces.)
FACE_MODEL        = "Facenet"
FACE_METRIC       = "euclidean_l2"
FACENET_THRESHOLD = float(os.getenv("AEGIS_FACENET_THRESHOLD", "0.80"))

SUSPECT_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG")
_SAFE_SUSPECT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,127}$")

# ── Forensic models ────────────────────────────────────────────────
MODELS = {
    "damage":     {"path": os.path.join(MODEL_DIR, "aegis_damage_model_v3.keras"),  "classes": ['00-damage', '01-whole'],                                                            "output_type": "categorical", "model": None},
    "toolmarks":  {"path": os.path.join(MODEL_DIR, "aegis_toolmarks_model.keras"),  "classes": ['crazing', 'inclusion', 'patches', 'pitted_surface', 'rolled-in_scale', 'scratches'],"output_type": "categorical", "model": None},
    "bloodstain": {"path": os.path.join(MODEL_DIR, "blood_detector.keras"),          "classes": ['Non-Biological / Background', 'Biological / Bloodstain Confirmed'],               "output_type": "binary",      "model": None},
    "ballistics": {"path": os.path.join(MODEL_DIR, "aegis_ballistics_model.keras"),  "classes": ['Breech_Face', 'Firing_Pin'],                                                       "output_type": "categorical", "model": None},
}
for _cfg in MODELS.values():
    _cfg["lock"] = threading.Lock()  # one inference at a time per model; the event loop stays free

# DeepFace keeps internal model state; serialise calls into it.
FACE_LOCK = threading.Lock()


# ── DB ─────────────────────────────────────────────────────────────
def get_db():
    return ledger.connect(DB_PATH)


def extract_exif_data(image):
    meta = {"device_model": "Unknown", "timestamp": "Unknown", "gps_found": False}
    try:
        exif = image._getexif()
        if not exif: return meta
        for tag_id, value in exif.items():
            tag = ExifTags.TAGS.get(tag_id, tag_id)
            if   tag == "Model":            meta["device_model"] = str(value)
            elif tag == "DateTimeOriginal": meta["timestamp"]    = str(value)
            elif tag == "GPSInfo":          meta["gps_found"]    = True
    except Exception:
        pass
    return meta


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Initializing Aegis-Forensics AI Core v7")
    conn = get_db()
    try:
        sealed = ledger.init_db(conn)
    finally:
        conn.close()
    if sealed:
        print(f"  + Sealed {sealed} legacy ledger row(s) into the hash chain")
    for key, cfg in MODELS.items():
        try:
            MODELS[key]["model"] = tf.keras.models.load_model(cfg["path"])
            print(f"  + Loaded {key.upper()}")
        except Exception as e:
            print(f"  - {key} offline: {e}")
    yield
    print("Aegis shutdown")


app = FastAPI(title="Aegis-Forensics", version="7.0", lifespan=lifespan)

# No cookies or auth headers are used, so credentials stay off. Restrict origins
# in production with AEGIS_CORS_ORIGINS="https://your-frontend.example".
_origins = [o.strip() for o in os.getenv("AEGIS_CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # Stop browsers from content-sniffing stored evidence into something executable.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


# ── Static mounts ──────────────────────────────────────────────────
app.mount("/uploads",  StaticFiles(directory=UPLOAD_DIR),     name="uploads")
app.mount("/suspects", StaticFiles(directory=SUSPECT_DB_DIR), name="suspects")


# ── Helpers ────────────────────────────────────────────────────────
def _validate_gps(lat, lng):
    if (lat is None) != (lng is None):
        raise HTTPException(422, "gps_lat and gps_lng must be sent together.")
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(422, "GPS coordinates out of range.")


async def _accept_upload(file: UploadFile, client_hash):
    """Read, validate and hash an upload. Nothing touches disk or the ledger yet."""
    contents  = await read_upload(file)
    ext       = inspect_image(contents)
    file_hash = sha256_hex(contents)
    transit_verified = check_client_hash(client_hash, file_hash)
    return contents, ext, file_hash, transit_verified


def _persist(contents, ext, file_hash, request: Request):
    saved = store_upload(contents, UPLOAD_DIR, ext, file_hash)
    return f"{str(request.base_url).rstrip('/')}/uploads/{saved}"


def _local_path_for(file_path_url: str):
    if "/uploads/" not in (file_path_url or ""):
        return None
    name = os.path.basename(file_path_url.split("/uploads/")[-1])
    return os.path.join(UPLOAD_DIR, name) if name else None


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _classify(target, contents: bytes):
    image = Image.open(io.BytesIO(contents))
    meta  = extract_exif_data(image)
    image = image.convert("RGB").resize((224, 224))
    arr   = tf.expand_dims(tf.keras.preprocessing.image.img_to_array(image), 0)
    with target["lock"]:
        preds = target["model"].predict(arr, verbose=0)
    if target["output_type"] == "binary":
        score = float(preds[0][0]); idx = 1 if score > 0.5 else 0
        conf  = score if score > 0.5 else (1.0 - score)
    else:
        idx = int(np.argmax(preds[0])); conf = float(preds[0][idx])
    return target["classes"][idx], round(conf * 100, 2), meta


def _check_record(conn, row, officer_name, case_num):
    """Re-hash one evidence file, check its ledger row is unaltered, log the check."""
    row = dict(row)
    eid, original_hash, url = row["id"], row["sha256_hash"], row["file_path"] or ""
    record_intact = ledger.record_is_intact(row)
    local_path = _local_path_for(url)

    if not local_path or not os.path.exists(local_path):
        recomputed, result, integrity = None, "MISSING", "missing"
        detail = "File no longer on disk. Evidence may have been deleted or moved."
    else:
        recomputed = _sha256_file(local_path)
        if not record_intact:
            result, integrity = "TAMPERED", "compromised"
            detail = "LEDGER RECORD ALTERED — this row no longer matches its sealed hash, so its stored hash cannot be trusted."
        elif recomputed == original_hash:
            result, integrity = "INTACT", "verified"
            detail = "Hash match confirmed. File is unaltered."
        else:
            result, integrity = "TAMPERED", "compromised"
            detail = "HASH MISMATCH — file altered after capture."
    flagged = result != "INTACT"

    conn.execute("UPDATE evidence_ledger SET integrity = ? WHERE id = ?", (integrity, eid))
    conn.execute('''INSERT INTO integrity_checks (evidence_id,case_num,officer_name,timestamp,original_hash,recomputed_hash,file_path,result,flagged)
        VALUES (?,?,?,?,?,?,?,?,?)''',
        (eid, case_num, officer_name, ledger.utc_now(), original_hash, recomputed or "FILE_NOT_FOUND", url, result, int(flagged)))

    return {"evidence_id": eid, "filename": row["filename"], "file_path": url, "result": result,
            "integrity": integrity, "flagged": flagged, "original_hash": original_hash,
            "recomputed_hash": recomputed, "ledger_record_intact": record_intact, "detail": detail}


# ══════════════════════════════════════════════════════════════════
# /analyze
# ══════════════════════════════════════════════════════════════════
@app.post("/analyze")
async def analyze_evidence(
    request: Request, file: UploadFile = File(...),
    module_type: str = Form(...), officer_name: str = Form("Unknown Officer"),
    case_num: str = Form("CAS-UNKNOWN"), badge: str | None = Form(None),
    gps_lat: float | None = Form(None), gps_lng: float | None = Form(None),
    client_hash: str | None = Form(None),
):
    if module_type not in MODELS:
        raise HTTPException(400, "Invalid module.")
    target = MODELS[module_type]
    if target["model"] is None:
        raise HTTPException(503, f"{module_type} model offline.")
    _validate_gps(gps_lat, gps_lng)
    contents, ext, file_hash, transit_verified = await _accept_upload(file, client_hash)

    try:
        pred_name, conf_pct, meta = await run_in_threadpool(_classify, target, contents)
    except Exception as e:
        raise HTTPException(500, f"AI Error: {str(e)}")

    file_url = _persist(contents, ext, file_hash, request)
    conn = get_db()
    try:
        sealed = ledger.append_evidence(conn, {
            "case_num": case_num, "filename": file.filename, "file_path": file_url,
            "officer_name": officer_name, "badge": badge, "sha256_hash": file_hash,
            "client_hash": client_hash.strip().lower() if transit_verified else None,
            "module_used": module_type, "prediction": pred_name, "confidence": conf_pct,
            "gps_lat": gps_lat, "gps_lng": gps_lng,
        })
    finally:
        conn.close()
    return {"case_num": case_num, "filename": file.filename, "file_path": file_url, "hash": file_hash,
            "prediction": pred_name.replace("_"," "), "confidence": conf_pct, "module_used": module_type,
            "metadata": meta, "transit_verified": transit_verified,
            "ledger_id": sealed["id"], "row_hash": sealed["row_hash"], "prev_hash": sealed["prev_hash"]}


# ══════════════════════════════════════════════════════════════════
# /analyze-face
# ══════════════════════════════════════════════════════════════════
def _find_face(img):
    with FACE_LOCK:
        try:
            return DeepFace.find(img_path=img, db_path=SUSPECT_DB_DIR, model_name=FACE_MODEL,
                                 distance_metric=FACE_METRIC, enforce_detection=False, silent=True)
        except ValueError:
            return []


@app.post("/analyze-face")
async def analyze_face(
    request: Request, file: UploadFile = File(...),
    officer_name: str = Form("Unknown Officer"), case_num: str = Form("CAS-UNKNOWN"),
    badge: str | None = Form(None), gps_lat: float | None = Form(None),
    gps_lng: float | None = Form(None), client_hash: str | None = Form(None),
):
    _validate_gps(gps_lat, gps_lng)
    contents, ext, file_hash, transit_verified = await _accept_upload(file, client_hash)
    img = cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Could not decode image.")
    try:
        dfs = await run_in_threadpool(_find_face, img)
    except Exception as e:
        raise HTTPException(500, f"Facial Error: {str(e)}")

    match_name = "NO MATCH FOUND"; match_confidence = 0.0; match_distance = None; verdict = "NO MATCH"
    for df in dfs:
        if not df.empty:
            best = df.iloc[0]; match_distance = float(best.get("distance", 1.0))
            candidate = os.path.basename(best["identity"]).rsplit(".", 1)[0].replace("_"," ").upper()
            match_confidence = round(max(0.0, (1.0 - match_distance / FACENET_THRESHOLD)) * 100, 2)
            if match_distance <= FACENET_THRESHOLD:
                match_name = candidate; verdict = "CONFIRMED MATCH"
            else:
                match_name = f"LOW CONFIDENCE — {candidate}"
            break

    file_url = _persist(contents, ext, file_hash, request)
    conn = get_db()
    try:
        sealed = ledger.append_evidence(conn, {
            "case_num": case_num, "filename": file.filename, "file_path": file_url,
            "officer_name": officer_name, "badge": badge, "sha256_hash": file_hash,
            "client_hash": client_hash.strip().lower() if transit_verified else None,
            "module_used": "Facial Recognition", "prediction": match_name, "confidence": match_confidence,
            "gps_lat": gps_lat, "gps_lng": gps_lng,
        })
    finally:
        conn.close()
    return {"case_num": case_num, "filename": file.filename, "file_path": file_url, "hash": file_hash,
            "prediction": match_name, "confidence": match_confidence,
            "distance": round(match_distance, 4) if match_distance is not None else None,
            "verdict": verdict, "threshold": FACENET_THRESHOLD, "module_used": "Facial Recognition",
            "faces_detected": 1 if match_confidence > 0 else 0, "transit_verified": transit_verified,
            "ledger_id": sealed["id"], "row_hash": sealed["row_hash"], "prev_hash": sealed["prev_hash"]}


# ══════════════════════════════════════════════════════════════════
# /verify-suspect  —  1-to-1 FaceNet
# ══════════════════════════════════════════════════════════════════
def _verify_faces(probe, reference_path):
    with FACE_LOCK:
        return DeepFace.verify(img1_path=probe, img2_path=reference_path, model_name=FACE_MODEL,
                               distance_metric=FACE_METRIC, enforce_detection=False)


@app.post("/verify-suspect")
async def verify_suspect(
    request: Request, file: UploadFile = File(...),
    suspect_name: str = Form(...), officer_name: str = Form("Unknown Officer"),
    case_num: str = Form("CAS-UNKNOWN"), badge: str | None = Form(None),
    client_hash: str | None = Form(None),
):
    # suspect_name is joined into a filesystem path: allow plain names only.
    if not _SAFE_SUSPECT_NAME.match(suspect_name) or ".." in suspect_name:
        raise HTTPException(400, "Invalid suspect name.")
    reference_path = None
    for ext in SUSPECT_IMAGE_EXTS:
        c = os.path.join(SUSPECT_DB_DIR, f"{suspect_name}{ext}")
        if os.path.isfile(c): reference_path = c; break
    if reference_path is None:
        raise HTTPException(404, f"Suspect '{suspect_name}' not found in the watchlist.")

    contents, ext, file_hash, transit_verified = await _accept_upload(file, client_hash)
    probe = cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)
    if probe is None:
        raise HTTPException(400, "Could not decode probe.")

    try:
        res = await run_in_threadpool(_verify_faces, probe, reference_path)
    except Exception as e:
        raise HTTPException(500, f"FaceNet error: {str(e)}")

    distance   = round(float(res["distance"]), 4)
    threshold  = float(res.get("threshold", FACENET_THRESHOLD))
    is_match   = bool(res["verified"])
    confidence = round(max(0.0, (1.0 - distance / threshold)) * 100, 2)
    verdict    = "VERIFIED" if (is_match and confidence >= 70) else ("PROBABLE MATCH" if (is_match and confidence >= 40) else "NOT VERIFIED")
    suspect_display = suspect_name.replace("_", " ").upper()
    base_url = str(request.base_url).rstrip("/")
    ref_url  = f"{base_url}/suspects/{os.path.basename(reference_path)}"

    file_url = _persist(contents, ext, file_hash, request)
    conn = get_db()
    try:
        now = ledger.utc_now()
        conn.execute('''INSERT INTO suspect_verifications (case_num,officer_name,timestamp,probe_filename,probe_file_path,probe_hash,matched_suspect,distance,confidence,verdict,threshold_used)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
            (case_num, officer_name, now, file.filename, file_url, file_hash, suspect_display, distance, confidence, verdict, threshold))
        sealed = ledger.append_evidence(conn, {
            "case_num": case_num, "filename": file.filename, "file_path": file_url,
            "officer_name": officer_name, "badge": badge, "timestamp": now, "sha256_hash": file_hash,
            "client_hash": client_hash.strip().lower() if transit_verified else None,
            "module_used": "Suspect Verification", "prediction": f"{verdict} — {suspect_display}",
            "confidence": confidence,
        })
    finally:
        conn.close()

    return {"verdict": verdict, "is_match": is_match, "distance": distance, "threshold": threshold,
            "confidence": confidence, "suspect_name": suspect_display, "case_num": case_num,
            "officer_name": officer_name, "probe_file_path": file_url, "probe_hash": file_hash,
            "reference_image": os.path.basename(reference_path), "reference_url": ref_url,
            "module_used": "Suspect Verification", "transit_verified": transit_verified,
            "ledger_id": sealed["id"], "row_hash": sealed["row_hash"]}


# ══════════════════════════════════════════════════════════════════
# /verify-evidence-integrity  —  single record hash check
# ══════════════════════════════════════════════════════════════════
@app.post("/verify-evidence-integrity")
async def verify_evidence_integrity(
    evidence_id:  int = Form(...),
    officer_name: str = Form("Unknown Officer"),
    case_num:     str = Form("CAS-UNKNOWN")
):
    def work():
        conn = get_db()
        try:
            row = conn.execute("SELECT * FROM evidence_ledger WHERE id = ?", (evidence_id,)).fetchone()
            if row is None:
                return None
            return _check_record(conn, row, officer_name, case_num)
        finally:
            conn.close()

    result = await run_in_threadpool(work)
    if result is None:
        raise HTTPException(404, f"Evidence ID {evidence_id} not found.")
    return result


# ══════════════════════════════════════════════════════════════════
# /verify-case-integrity  —  batch hash check for entire case
# ══════════════════════════════════════════════════════════════════
@app.post("/verify-case-integrity")
async def verify_case_integrity(
    case_num: str = Form(...),
    officer_name: str = Form("Unknown Officer")
):
    def work():
        conn = get_db()
        try:
            rows = conn.execute("SELECT * FROM evidence_ledger WHERE case_num = ? ORDER BY id ASC", (case_num,)).fetchall()
            return [_check_record(conn, row, officer_name, case_num) for row in rows]
        finally:
            conn.close()

    results = await run_in_threadpool(work)
    if not results:
        raise HTTPException(404, f"No evidence for case {case_num}")
    intact   = sum(r["result"] == "INTACT"   for r in results)
    tampered = sum(r["result"] == "TAMPERED" for r in results)
    missing  = sum(r["result"] == "MISSING"  for r in results)
    return {"case_num": case_num, "total": len(results), "intact": intact, "tampered": tampered,
            "missing": missing, "all_clear": (tampered == 0 and missing == 0), "records": results}


# ══════════════════════════════════════════════════════════════════
# /verify-chain  —  walk the whole hash-chained ledger
# ══════════════════════════════════════════════════════════════════
@app.get("/verify-chain")
async def verify_chain():
    def work():
        conn = get_db()
        try:
            return ledger.verify_chain(conn)
        finally:
            conn.close()
    return await run_in_threadpool(work)


# ══════════════════════════════════════════════════════════════════
# /health  —  liveness + which AI modules are loaded (used by the UI status badge)
# ══════════════════════════════════════════════════════════════════
@app.get("/health")
async def health():
    models = {key: cfg["model"] is not None for key, cfg in MODELS.items()}
    return {"status": "ok" if all(models.values()) else "degraded", "models": models}


# ══════════════════════════════════════════════════════════════════
# /list-suspects  /get-verifications  /get-ledger
# ══════════════════════════════════════════════════════════════════
@app.get("/list-suspects")
async def list_suspects():
    valid = {".jpg",".jpeg",".png"}
    files = [f for f in sorted(os.listdir(SUSPECT_DB_DIR)) if os.path.splitext(f)[1].lower() in valid]
    return {"suspects": [{"filename": f, "name": os.path.splitext(f)[0].replace("_"," ").upper(),
                           "key": os.path.splitext(f)[0]} for f in files],
            "count": len(files)}

@app.get("/get-verifications")
async def get_verifications(case_num: str = None):
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM suspect_verifications" + (" WHERE case_num = ?" if case_num else "") + " ORDER BY id DESC",
                            (case_num,) if case_num else ()).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]

@app.get("/get-ledger")
async def get_ledger():
    try:
        conn = get_db()
        try:
            rows = conn.execute("SELECT * FROM evidence_ledger ORDER BY id DESC").fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        raise HTTPException(500, f"DB Error: {str(e)}")
