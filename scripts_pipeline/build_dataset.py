"""Build the binary blood / non-blood training corpus from the raw source datasets.

    python scripts_pipeline/datasets.py fetch blood_cells malaria gi_bleeding wound ham10000 animals10
    python scripts_pipeline/build_dataset.py

Writes aegis_data/bloodstain_dataset/{train,val,test}/{blood,non_blood}/ and
manifest.csv (split, label, source dataset and group of every image). Compared
with the first version of this script it:

* removes exact duplicates (by SHA-256). The malaria download contains every
  image twice, which made ~39% of the old "blood" class duplicates that could
  land on both sides of the train/validation split;
* includes the 226 GI-bleeding images, which the old script skipped twice over:
  they sit one folder deeper than its paths, and they are .bmp files;
* stops with an error if a source folder is missing or still holds Git LFS
  pointer files, instead of silently copying nothing;
* walks folders in sorted order, so the output is the same on every machine;
* splits train/val/test (70/15/15) itself, keeping related images together
  (all cells cut from one malaria slide photo; every augmented copy of one
  BCCD blood-smear image; all frames from one capsule-endoscopy exam) and stratifying by label *and* source dataset, so the
  test set can report accuracy per source.
"""

import csv
import hashlib
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from split_ballistics import SPLITS, assign_splits  # noqa: E402

SOURCE_DIR = "./aegis_data/bloodstain"           # raw source datasets
OUTPUT_DIR = "./aegis_data/bloodstain_dataset"   # training corpus (rebuilt from scratch)
VALID_EXT = (".jpg", ".jpeg", ".png", ".bmp")
LFS_PREFIX = b"version https://git-lfs"

SPLIT_FRACTIONS = (0.70, 0.15, 0.15)
SEED = 123

# (label, source id, folder relative to SOURCE_DIR, folder name to keep — None keeps all images)
SOURCES = [
    ("blood",     "blood_cells", "blood/blood_cell",                 None),
    ("blood",     "malaria",     "blood/malaria_blood",              None),
    ("blood",     "gi_bleeding", "blood/gastrointestinal_bleeding",  "Lesion"),
    ("blood",     "wound",       "blood/wound/data_wound_seg",       "train_images"),
    ("non_blood", "ham10000",    "non_blood/animal_img",             None),   # folder name is misleading
    ("non_blood", "animals10",   "non_blood/skin_cancer/raw-img",    None),   # folder name is misleading
    ("non_blood", "gi_bleeding", "blood/gastrointestinal_bleeding",  "Normal"),
]

_BCCD_RE = re.compile(r"^(?:BloodImage_0*(\d+)|_(\d+)_\d+)\.", re.IGNORECASE)


def group_key(source, path, digest):
    """Images that must land in the same split share a key."""
    name = os.path.basename(path)
    if source == "malaria" and "_cell_" in name:
        return "malaria:" + name.split("_cell_")[0]          # one slide photo -> many cell crops
    if source == "gi_bleeding":                             # <patient>_<date>_<frame>.bmp -> one exam
        parts = os.path.splitext(name)[0].split("_")
        if len(parts) >= 3:
            return "gi:" + "_".join(parts[:2])
    if source == "blood_cells":
        m = _BCCD_RE.match(name)
        if m:                                                 # BCCD image N and its augmented copies _N_*
            return f"bccd:{int(m.group(1) or m.group(2))}"
    return f"{source}:{digest}"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_images(folder, keep_dir=None):
    """Image files under folder (sorted); with keep_dir, only those inside a folder of that name."""
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        if keep_dir and keep_dir not in os.path.relpath(root, folder).split(os.sep):
            continue
        for name in sorted(files):
            if name.lower().endswith(VALID_EXT):
                yield os.path.join(root, name)


def main():
    missing = sorted({rel for _, _, rel, _ in SOURCES if not os.path.isdir(os.path.join(SOURCE_DIR, rel))})
    if missing:
        sys.exit("Missing source folders:\n  " + "\n  ".join(missing)
                 + "\nFetch them with: python scripts_pipeline/datasets.py fetch")

    # 1. Collect, de-duplicate and group.
    seen = {}           # sha256 -> label of the first copy
    items = []
    dupes = conflicts = 0
    for label, source, rel, keep_dir in SOURCES:
        added = 0
        for src in iter_images(os.path.join(SOURCE_DIR, rel), keep_dir):
            with open(src, "rb") as f:
                if f.read(len(LFS_PREFIX)) == LFS_PREFIX:
                    sys.exit(f"{src} is a Git LFS pointer, not an image. Fetch the real files first.")
            digest = sha256_file(src)
            if digest in seen:
                dupes += 1
                conflicts += seen[digest] != label
                continue
            seen[digest] = label
            items.append({"label": label, "source": source, "path": src, "sha256": digest,
                          "group": group_key(source, src, digest),
                          "file": digest[:20] + os.path.splitext(src)[1].lower()})
            added += 1
        print(f"{label:<9} {added:>6}  {source:<12} {rel}" + (f" ({keep_dir} only)" if keep_dir else ""))
        if added == 0:
            sys.exit(f"No images found in {rel}" + (f" under a '{keep_dir}' folder" if keep_dir else ""))

    # 2. Split whole groups, stratified by label and source.
    groups = {}
    for it in items:
        groups.setdefault(it["group"], []).append(it)
    strata = {gid: [{"label": f"{it['label']}|{it['source']}"} for it in members] for gid, members in groups.items()}
    assignment = assign_splits(strata, SPLIT_FRACTIONS, SEED)

    # 3. Write.
    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    for split in SPLITS:
        for label in ("blood", "non_blood"):
            os.makedirs(os.path.join(OUTPUT_DIR, split, label))
    counts = {}
    rows = []
    for it in items:
        split = assignment[it["group"]]
        shutil.copy2(it["path"], os.path.join(OUTPUT_DIR, split, it["label"], it["file"]))
        counts[(split, it["label"])] = counts.get((split, it["label"]), 0) + 1
        rows.append({"split": split, "label": it["label"], "source": it["source"], "group": it["group"],
                     "file": it["file"], "sha256": it["sha256"],
                     "source_path": os.path.relpath(it["path"], SOURCE_DIR).replace(os.sep, "/")})
    with open(os.path.join(OUTPUT_DIR, "manifest.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["split"], r["label"], r["file"])))

    print("\nDATASET BUILD COMPLETE")
    for split in SPLITS:
        print(f"{split:<5}  blood {counts.get((split, 'blood'), 0):>6}   non_blood {counts.get((split, 'non_blood'), 0):>6}")
    print(f"{len(groups)} groups; skipped {dupes} exact duplicates"
          + (f" ({conflicts} appeared under both labels; first label kept)" if conflicts else ""))


if __name__ == "__main__":
    main()
