"""Build the binary blood / non-blood training corpus from the raw source datasets.

    python scripts_pipeline/datasets.py fetch blood_cells malaria gi_bleeding wound ham10000 animals10
    python scripts_pipeline/build_dataset.py

Writes aegis_data/bloodstain_dataset/{blood,non_blood}/. Compared with the
first version of this script it:

* removes exact duplicates (by SHA-256). The malaria download contains every
  image twice, which made ~39% of the old "blood" class duplicates that could
  land on both sides of the train/validation split;
* finds the GI-bleeding Lesion/Normal folders wherever they sit (the old paths
  missed the extra GastrointestinalBleeding/ level, so all 226 were skipped);
* stops with an error if a source folder is missing or still holds Git LFS
  pointer files, instead of silently copying nothing;
* walks folders in sorted order, so the output is the same on every machine.
"""

import hashlib
import os
import shutil
import sys

SOURCE_DIR = "./aegis_data/bloodstain"           # raw source datasets
OUTPUT_DIR = "./aegis_data/bloodstain_dataset"   # training corpus (rebuilt from scratch)
VALID_EXT = (".jpg", ".jpeg", ".png")
LFS_PREFIX = b"version https://git-lfs"

# (label, folder relative to SOURCE_DIR, folder name to keep — None keeps all images)
SOURCES = [
    ("blood",     "blood/blood_cell",                 None),
    ("blood",     "blood/malaria_blood",              None),
    ("blood",     "blood/gastrointestinal_bleeding",  "Lesion"),
    ("blood",     "blood/wound/data_wound_seg",       "train_images"),
    ("non_blood", "non_blood/animal_img",             None),   # HAM10000 skin lesions (folder name is misleading)
    ("non_blood", "non_blood/skin_cancer/raw-img",    None),   # Animals-10 (folder name is misleading)
    ("non_blood", "blood/gastrointestinal_bleeding",  "Normal"),
]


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
    missing = [rel for _, rel, _ in SOURCES if not os.path.isdir(os.path.join(SOURCE_DIR, rel))]
    if missing:
        sys.exit("Missing source folders:\n  " + "\n  ".join(missing)
                 + "\nFetch them with: python scripts_pipeline/datasets.py fetch")

    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    for label in ("blood", "non_blood"):
        os.makedirs(os.path.join(OUTPUT_DIR, label))

    seen = {}           # sha256 -> label of the first copy
    counts = {"blood": 0, "non_blood": 0}
    dupes = conflicts = 0
    for label, rel, keep_dir in SOURCES:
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
            ext = os.path.splitext(src)[1].lower()
            # Name by content hash: stable across runs and no collisions between sources.
            shutil.copy2(src, os.path.join(OUTPUT_DIR, label, f"{digest[:20]}{ext}"))
            counts[label] += 1
            added += 1
        print(f"{label:<9} {added:>6}  {rel}" + (f" ({keep_dir} only)" if keep_dir else ""))
        if added == 0:
            sys.exit(f"No images found in {rel}" + (f" under a '{keep_dir}' folder" if keep_dir else ""))

    print("\nDATASET BUILD COMPLETE")
    print(f"Blood images:     {counts['blood']}")
    print(f"Non-blood images: {counts['non_blood']}")
    print(f"Skipped {dupes} exact duplicates" + (f" ({conflicts} appeared under both labels; first label kept)" if conflicts else ""))


if __name__ == "__main__":
    main()
