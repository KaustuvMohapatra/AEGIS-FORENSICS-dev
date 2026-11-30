"""Dataset registry, fetch/verify/package tool and the bloodstain corpus builder."""

import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts_pipeline"))
import build_dataset  # noqa: E402
import datasets as dt  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── the committed registry and manifests ──────────────────────────

def test_registry_manifests_are_consistent():
    reg = dt.load_registry()
    ids = [d["id"] for d in reg["datasets"]]
    assert len(ids) == len(set(ids))
    paths = [d["path"].rstrip("/") + "/" for d in reg["datasets"]] + [d["path"] + "/" for d in reg["derived"]]
    for a in paths:  # no dataset folder nests inside another
        assert not any(b != a and b.startswith(a) for b in paths), a
    for ds in reg["datasets"]:
        assert {"url", "note"} & set(ds["source"]), ds["id"]
        assert "confirmed" in ds["licence"]
        rows = dt.read_manifest(reg, ds)
        assert rows, ds["id"]
        assert len({p for p, _, _ in rows}) == len(rows)
        for p, size, digest in rows:
            assert p.startswith(ds["path"] + "/") and ".." not in p.split("/")
            assert size > 0 and re.fullmatch(r"[0-9a-f]{64}", digest)


# ── fixtures ──────────────────────────────────────────────────────

@pytest.fixture
def env(tmp_path):
    """A tiny registry with one dataset whose real files live under tmp/src."""
    src = tmp_path / "src"
    files = {"demo/a/one.jpg": b"one" * 100, "demo/a/two.jpg": b"two" * 50, "demo/b/three.png": b"3" * 7}
    for rel, data in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(data)
    regdir = tmp_path / "reg"
    (regdir / "manifests").mkdir(parents=True)
    reg = {"schema": 1, "root": "aegis_data", "git_fallback": {"commit": "0" * 40},
           "datasets": [{"id": "demo", "path": "demo", "title": "t", "source": {"url": None, "note": "n"},
                         "licence": {"name": "x", "confirmed": False}, "mirror": None}],
           "derived": []}
    (regdir / "registry.json").write_text(json.dumps(reg))
    loaded = dt.load_registry(str(regdir / "registry.json"))
    dt.write_manifest(loaded, loaded["datasets"][0],
                      [(rel, len(d), hashlib.sha256(d).hexdigest()) for rel, d in files.items()])
    return {"src": src, "reg": str(regdir / "registry.json"), "files": files, "tmp": tmp_path}


def run(env, *argv, root=None):
    return dt.main(["--registry", env["reg"], "--root", str(root or env["src"]), *argv])


# ── verify / package / fetch ──────────────────────────────────────

def test_verify_detects_each_kind_of_problem(env, capsys):
    assert run(env, "verify", "--hash") == 0
    src = env["src"]
    (src / "demo/a/one.jpg").write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:ab\nsize 300\n")
    (src / "demo/a/two.jpg").write_bytes(b"x" * 150)              # same size, different content
    (src / "demo/b/three.png").unlink()
    assert run(env, "verify") == 1                                # size-only check misses the swap…
    out = capsys.readouterr().out
    assert "lfs_pointer: demo/a/one.jpg" in out and "missing: demo/b/three.png" in out
    assert "hash_mismatch" not in out
    assert run(env, "verify", "--hash") == 1                      # …the hash check catches it
    assert "hash_mismatch: demo/a/two.jpg" in capsys.readouterr().out


def test_package_then_fetch_round_trip(env, tmp_path, capsys):
    dist = tmp_path / "dist"
    assert run(env, "package", "--out", str(dist), "--url-prefix", dist.as_uri()) == 0
    reg = json.loads(open(env["reg"]).read())
    mirror = reg["datasets"][0]["mirror"]
    assert mirror["url"] == dist.as_uri() + "/demo.tar.gz"
    assert mirror["sha256"] == hashlib.sha256((dist / "demo.tar.gz").read_bytes()).hexdigest()

    # Re-packaging is byte-identical and keeps the URL even without --url-prefix.
    first = (dist / "demo.tar.gz").read_bytes()
    assert run(env, "package", "--out", str(dist)) == 0
    assert (dist / "demo.tar.gz").read_bytes() == first
    assert json.loads(open(env["reg"]).read())["datasets"][0]["mirror"]["url"] == mirror["url"]

    root = tmp_path / "fresh"
    assert run(env, "fetch", root=root) == 0
    for rel, data in env["files"].items():
        assert (root / rel).read_bytes() == data
    assert "verified 3 files" in capsys.readouterr().out
    assert run(env, "fetch", root=root) == 0
    assert "already present" in capsys.readouterr().out


def test_package_refuses_lfs_pointers(env, tmp_path):
    (env["src"] / "demo/a/one.jpg").write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
    assert run(env, "package", "--out", str(tmp_path / "dist")) == 2
    assert not (tmp_path / "dist" / "demo.tar.gz").exists()


def test_fetch_rejects_archive_with_wrong_hash(env, tmp_path, capsys):
    dist = tmp_path / "dist"
    run(env, "package", "--out", str(dist), "--url-prefix", dist.as_uri())
    with open(dist / "demo.tar.gz", "ab") as f:
        f.write(b"tampered")
    root = tmp_path / "fresh"
    assert run(env, "fetch", root=root) == 1
    assert "does not match the registry" in capsys.readouterr().out
    assert not (root / "demo").exists()


def _evil_archive(path, members):
    with tarfile.open(path, "w:gz") as tar:
        for name, kind in members:
            info = tarfile.TarInfo(name)
            if kind == "symlink":
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                tar.addfile(info)
            else:
                data = b"x"
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize("member", [
    ("demo/../../escape.jpg", "file"),
    ("/abs/escape.jpg", "file"),
    ("other/inside_root.jpg", "file"),
    ("demo/a/not_in_manifest.jpg", "file"),
    ("demo/a/one.jpg", "symlink"),
])
def test_safe_extract_rejects_hostile_members(env, tmp_path, member):
    reg = dt.load_registry(env["reg"])
    ds = reg["datasets"][0]
    archive = tmp_path / "evil.tar.gz"
    _evil_archive(archive, [member])
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(dt.DatasetError):
        dt.safe_extract(str(archive), ds, str(root), {p for p, _, _ in dt.read_manifest(reg, ds)})
    assert not (tmp_path / "escape.jpg").exists()
    assert list(root.rglob("*.jpg")) == []


def test_fetch_without_mirror_points_to_source(env, tmp_path, capsys):
    assert run(env, "fetch", root=tmp_path / "fresh") == 1
    assert "no mirror configured" in capsys.readouterr().out


# ── build_dataset.py ──────────────────────────────────────────────

def _img(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.fixture
def blood_sources(tmp_path, monkeypatch):
    s = tmp_path / "bloodstain"
    _img(s / "blood/blood_cell/dataset-master/JPEGImages/a.jpg", b"cell-a")
    _img(s / "blood/malaria_blood/cell_images/Parasitized/p.png", b"malaria-p")
    _img(s / "blood/malaria_blood/cell_images/cell_images/Parasitized/p.png", b"malaria-p")  # nested duplicate
    _img(s / "blood/gastrointestinal_bleeding/GastrointestinalBleeding/Lesion/7214_20220628_00008.bmp", b"lesion")
    _img(s / "blood/gastrointestinal_bleeding/GastrointestinalBleeding/Normal/n.jpg", b"normal")
    _img(s / "blood/wound/data_wound_seg/train_images/w.png", b"wound")
    _img(s / "blood/wound/data_wound_seg/train_masks/w.png", b"mask")                          # not used
    _img(s / "non_blood/animal_img/HAM10000_images_part_1/h.jpg", b"ham")
    _img(s / "non_blood/skin_cancer/raw-img/cane/d.jpeg", b"dog")
    monkeypatch.setattr(build_dataset, "SOURCE_DIR", str(s))
    monkeypatch.setattr(build_dataset, "OUTPUT_DIR", str(tmp_path / "out"))
    return tmp_path


def _built(out, label):
    return sorted(p.read_bytes() for split in ("train", "val", "test") for p in (out / split / label).iterdir())


def test_build_dataset_dedupes_and_includes_gi_bleeding(blood_sources):
    build_dataset.main()
    out = blood_sources / "out"
    assert _built(out, "blood") == sorted([b"cell-a", b"malaria-p", b"lesion", b"wound"])
    assert _built(out, "non_blood") == sorted([b"ham", b"dog", b"normal"])
    rows = list(csv.DictReader(open(out / "manifest.csv")))
    assert {r["source"] for r in rows} == {"blood_cells", "malaria", "gi_bleeding", "wound", "ham10000", "animals10"}
    # Rebuilding gives identical output.
    first = (out / "manifest.csv").read_text()
    build_dataset.main()
    assert (out / "manifest.csv").read_text() == first


def test_build_dataset_keeps_related_images_in_one_split(tmp_path, monkeypatch):
    s = tmp_path / "bloodstain"
    for slide in range(30):
        for cell in range(4):
            _img(s / f"blood/malaria_blood/cell_images/Parasitized/C{slide}P1ThinF_IMG_2015_{slide}_cell_{cell}.png",
                 f"m{slide}-{cell}".encode())
    for n in range(30):
        _img(s / f"blood/blood_cell/dataset-master/JPEGImages/BloodImage_{n:05d}.jpg", f"b{n}".encode())
        for k in range(3):
            _img(s / f"blood/blood_cell/dataset2-master/images/TRAIN/X/_{n}_{k}{n}.jpeg", f"a{n}-{k}".encode())
    for d in ("blood/gastrointestinal_bleeding/G/Lesion/l", "blood/gastrointestinal_bleeding/G/Normal/n",
              "blood/wound/data_wound_seg/train_images/w", "non_blood/animal_img/p/h", "non_blood/skin_cancer/raw-img/c/d"):
        for i in range(20):
            _img(s / f"{d}{i}.jpg", f"{d}{i}".encode())
    monkeypatch.setattr(build_dataset, "SOURCE_DIR", str(s))
    monkeypatch.setattr(build_dataset, "OUTPUT_DIR", str(tmp_path / "out"))
    build_dataset.main()
    rows = list(csv.DictReader(open(tmp_path / "out" / "manifest.csv")))
    split_of = {}
    for r in rows:
        assert split_of.setdefault(r["group"], r["split"]) == r["split"], r["group"]
    assert len({r["group"] for r in rows if r["source"] == "malaria"}) == 30
    assert len({r["group"] for r in rows if r["source"] == "blood_cells"}) == 30
    for source in ("malaria", "blood_cells", "ham10000"):   # every source reaches the test split
        assert any(r["source"] == source and r["split"] == "test" for r in rows)


def test_gi_frames_from_one_exam_share_a_group():
    assert build_dataset.group_key("gi_bleeding", "x/Lesion/72140026681_20220628_00008.bmp", "h1") == \
        build_dataset.group_key("gi_bleeding", "x/Normal/72140026681_20220628_00031.bmp", "h2")
    assert build_dataset.group_key("gi_bleeding", "a/72140026681_20220628_00008.bmp", "h") != \
        build_dataset.group_key("gi_bleeding", "a/72140026681_20220701_00008.bmp", "h")


def test_build_dataset_fails_loudly(blood_sources):
    src = blood_sources / "bloodstain"
    (src / "non_blood/animal_img/HAM10000_images_part_1/h.jpg").write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
    with pytest.raises(SystemExit, match="LFS pointer"):
        build_dataset.main()
    shutil.rmtree(src / "blood/wound")
    with pytest.raises(SystemExit, match="Missing source folders"):
        build_dataset.main()


def test_download_token_only_sent_to_its_host(monkeypatch, tmp_path):
    seen = []

    class Resp:
        status, headers = 200, {}
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self, n): return b""

    def fake_urlopen(req, timeout=0):
        seen.append((req.full_url, dict(req.unredirected_hdrs), dict(req.headers)))
        return Resp()

    monkeypatch.setattr(dt.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("AEGIS_DATA_TOKEN", "secret")
    dt.download("https://huggingface.co/datasets/o/r/resolve/main/x.tar.gz", str(tmp_path / "a"))
    dt.download("https://example.org/x.tar.gz", str(tmp_path / "b"))
    (_, hf_unredirected, hf_headers), (_, other_unredirected, other_headers) = seen
    assert hf_unredirected == {"Authorization": "Bearer secret"}
    assert "Authorization" not in hf_headers                 # not carried across redirects
    assert not other_unredirected and "Authorization" not in other_headers


def test_materialize_lfs_replaces_pointers_from_store(env, tmp_path):
    reg = dt.load_registry(env["reg"])
    ds = reg["datasets"][0]
    store = tmp_path / "store"
    for rel, data in env["files"].items():
        digest = hashlib.sha256(data).hexdigest()
        (store / digest[:2] / digest[2:4]).mkdir(parents=True, exist_ok=True)
        (store / digest[:2] / digest[2:4] / digest).write_bytes(data)
    root = tmp_path / "root"
    (root / "demo/a").mkdir(parents=True)
    (root / "demo/a/one.jpg").write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:x\nsize 300\n")
    assert dt.materialize_lfs(reg, ds, str(root), str(store)) == 3
    assert dt.problems(dt.check_dataset(reg, ds, str(root), full_hash=True)) == 0
    assert dt.materialize_lfs(reg, ds, str(root), str(store)) == 0
