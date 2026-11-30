"""Test setup: runs the API without TensorFlow, DeepFace or OpenCV installed.

Those heavy modules are replaced with light stubs *before* api.app is imported,
so the ledger, upload validation and HTTP behaviour can be tested anywhere
(CI included) in a couple of seconds. Real model accuracy is out of scope here.
"""
import importlib
import io
import sys
import types

import numpy as np
import pytest
from PIL import Image


class FakeModel:
    """Stands in for a Keras model: always predicts class 0 with 0.9 confidence."""
    def __init__(self, n_classes):
        self.n_classes = n_classes

    def predict(self, arr, verbose=0):
        out = np.full((1, self.n_classes), 0.1 / max(self.n_classes - 1, 1), dtype=np.float32)
        out[0, 0] = 0.9
        return out


def _install_stubs():
    tf = types.ModuleType("tensorflow")
    tf.expand_dims = lambda arr, axis: np.expand_dims(arr, axis)
    keras = types.SimpleNamespace(
        models=types.SimpleNamespace(load_model=lambda path: (_ for _ in ()).throw(OSError("stub: no model"))),
        preprocessing=types.SimpleNamespace(image=types.SimpleNamespace(
            img_to_array=lambda img: np.asarray(img, dtype=np.float32))),
    )
    tf.keras = keras
    sys.modules["tensorflow"] = tf

    cv2 = types.ModuleType("cv2")
    cv2.IMREAD_COLOR = 1
    def imdecode(buf, flag):
        try:
            return np.asarray(Image.open(io.BytesIO(buf.tobytes())).convert("RGB"))
        except Exception:
            return None
    cv2.imdecode = imdecode
    sys.modules["cv2"] = cv2

    deepface_pkg = types.ModuleType("deepface")
    deepface_pkg.DeepFace = types.SimpleNamespace(
        find=lambda **kw: [],
        verify=lambda **kw: {"distance": 0.2, "threshold": 0.8, "verified": True},
    )
    sys.modules["deepface"] = deepface_pkg


@pytest.fixture
def app_module(tmp_path, monkeypatch):
    _install_stubs()
    monkeypatch.setenv("AEGIS_DB_PATH", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("AEGIS_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("AEGIS_SUSPECT_DIR", str(tmp_path / "suspects"))
    monkeypatch.setenv("AEGIS_MAX_UPLOAD_MB", "1")
    for mod in ("api.app", "api.uploads"):
        sys.modules.pop(mod, None)
    app = importlib.import_module("api.app")
    return app


@pytest.fixture
def client(app_module):
    from fastapi.testclient import TestClient
    with TestClient(app_module.app) as c:  # runs lifespan → init_db
        for key, cfg in app_module.MODELS.items():
            cfg["model"] = FakeModel(len(cfg["classes"]))
        yield c


def make_png(color=(200, 30, 30), size=(8, 8)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()
