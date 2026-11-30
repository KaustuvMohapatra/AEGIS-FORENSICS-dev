"""The ballistics split must never put one cartridge case on both sides."""

import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts_pipeline"))
import split_ballistics as sb  # noqa: E402


def test_specimen_key_links_scans_and_augmented_copies():
    keys = {sb.specimen_key(n) for n in (
        "CWRBF0025.png", "CWSBF0025.png", "CWRFP0025.png",
        "aug_CWRBF0025_0_2155.jpg", "aug_CWRFP0025_9_7654321.jpg",
    )}
    assert keys == {"specimen-0025"}
    assert sb.specimen_key("CWRBF0026.png") != sb.specimen_key("CWRBF0025.png")
    assert sb.specimen_key("other_image.png") == "file-other_image"


def test_source_stem_and_augmented_detection():
    assert sb.source_stem("aug_CWRBF0001_3_998877.jpg") == "CWRBF0001"
    assert sb.source_stem("CWRBF0001.png") == "CWRBF0001"
    assert sb.is_augmented("aug_x_1_2.jpg") and not sb.is_augmented("CWRBF0001.png")


def test_identical_files_are_grouped_together():
    items = [
        {"label": "Breech_Face", "file": "CWRBF0001.png", "sha256": "aa"},
        {"label": "Breech_Face", "file": "CWRBF0002.png", "sha256": "aa"},  # duplicate bytes
        {"label": "Firing_Pin", "file": "CWRFP0003.png", "sha256": "bb"},
    ]
    groups = sb.build_groups(items)
    assert len(groups) == 2
    assert sorted(len(g) for g in groups.values()) == [1, 2]


def _items(n_specimens=90):
    items = []
    for i in range(1, n_specimens + 1):
        items += [
            {"label": "Breech_Face", "file": f"CWRBF{i:04d}.png", "sha256": f"r{i}"},
            {"label": "Breech_Face", "file": f"CWSBF{i:04d}.png", "sha256": f"s{i}"},
            {"label": "Firing_Pin", "file": f"CWRFP{i:04d}.png", "sha256": f"f{i}"},
        ]
    return items


def test_assign_splits_is_grouped_deterministic_and_proportional():
    groups = sb.build_groups(_items())
    a = sb.assign_splits(groups, seed=7)
    assert a == sb.assign_splits(groups, seed=7)
    assert set(a) == set(groups)

    counts = {s: sum(len(groups[g]) for g in a if a[g] == s) for s in sb.SPLITS}
    total = sum(counts.values())
    for split, frac in zip(sb.SPLITS, sb.DEFAULT_FRACTIONS):
        assert abs(counts[split] / total - frac) < 0.03, counts
    for split in sb.SPLITS:  # every split sees every class
        labels = {it["label"] for g in a if a[g] == split for it in groups[g]}
        assert labels == {"Breech_Face", "Firing_Pin"}


def test_assign_splits_rejects_bad_fractions():
    with pytest.raises(ValueError):
        sb.assign_splits({}, fractions=(0.5, 0.5, 0.5))


def _make_source(root, n_specimens=20):
    for i in range(1, n_specimens + 1):
        for label, prefix in (("Breech_Face", "CWRBF"), ("Breech_Face", "CWSBF"), ("Firing_Pin", "CWRFP")):
            d = root / label
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{prefix}{i:04d}.png").write_bytes(f"{prefix}{i}".encode())
    # Stale augmented output from the old pipeline must be ignored.
    (root / "Breech_Face" / "aug_CWRBF0001_0_1234.jpg").write_bytes(b"old aug")


def test_end_to_end_split_is_clean_and_check_catches_leaks(tmp_path):
    src, out = tmp_path / "ready", tmp_path / "split"
    _make_source(src)
    sb.main(["--source", str(src), "--output", str(out), "--manifest-copy", str(tmp_path / "m.csv")])
    assert (tmp_path / "m.csv").read_text() == (out / "manifest.csv").read_text()

    assert sb.check_split(str(out)) == []
    manifest = (out / "manifest.csv").read_text().splitlines()
    assert len(manifest) == 1 + 60  # header + originals only
    assert not any("aug_" in line for line in manifest)

    # An augmented copy outside train is a leak.
    test_bf = out / "test" / "Breech_Face"
    victim = sorted(os.listdir(test_bf))[0]
    aug = test_bf / f"aug_{victim[:-4]}_0_42.jpg"
    aug.write_bytes(b"x")
    problems = sb.check_split(str(out))
    assert any("augmented file outside train" in p for p in problems)
    aug.unlink()

    # So is a copy of a test image's specimen in train.
    shutil.copy(test_bf / victim, out / "train" / "Breech_Face" / victim)
    problems = sb.check_split(str(out))
    assert any("specimen" in p for p in problems)
    assert any("file hash" in p for p in problems)


def test_refuses_lfs_pointer_files(tmp_path):
    d = tmp_path / "ready" / "Breech_Face"
    d.mkdir(parents=True)
    (d / "CWRBF0001.png").write_text("version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 1\n")
    with pytest.raises(SystemExit, match="LFS"):
        sb.main(["--source", str(tmp_path / "ready"), "--output", str(tmp_path / "out"), "--manifest-copy", ""])
