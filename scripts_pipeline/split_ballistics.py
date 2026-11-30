"""Leakage-free train / val / test split for the ballistics dataset.

Why this exists
---------------
The original pipeline wrote 10 augmented copies of every image into the same
class folder (expand_ballistics.py) and only then made a random 80/20 split
(train_ballistics.py). Every validation image therefore had its own source image
-- and up to 10 rotated / re-lit copies of it -- in the training set, so the
reported validation accuracy measured memorisation, not generalisation.

This script splits the ORIGINAL images *before* any augmentation:

* Images are grouped by specimen number (CWRBF0001, CWSBF0001 and CWRFP0001
  are three scans of cartridge case 0001), so one physical casing never appears
  on both sides of a split.
* Byte-identical files are also forced into the same group.
* Groups are dealt into train / val / test so each split gets roughly the
  requested share of every class.

Output:  aegis_data/ballistics_split/{train,val,test}/<class>/<file>
         aegis_data/ballistics_split/manifest.csv
         (copied to scripts_evaluation/metric_reports/ballistics_split_manifest.csv)

Run from the repository root, after prep_ballistics.py and before
expand_ballistics.py:

    python scripts_pipeline/split_ballistics.py
    python scripts_pipeline/split_ballistics.py --check   # re-verify an existing split
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import random
import re
import shutil
import sys
from collections import Counter, defaultdict

SOURCE_DIR = "aegis_data/ballistics_ready"
OUTPUT_DIR = "aegis_data/ballistics_split"
# A copy of the manifest is kept under version control (the split folder is not).
MANIFEST_COPY = "scripts_evaluation/metric_reports/ballistics_split_manifest.csv"
SPLITS = ("train", "val", "test")
DEFAULT_FRACTIONS = (0.70, 0.15, 0.15)
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")

# NIST-style names: CW + R/S + BF/FP + specimen number, e.g. CWRBF0001.png
_SPECIMEN_RE = re.compile(r"CW[A-Z]{1,2}(?:BF|FP|EM)?0*(\d+)", re.IGNORECASE)
# Files written by expand_ballistics.py: aug_<source stem>_<index>_<random>.jpg
_AUG_RE = re.compile(r"^aug_(.+?)_\d+_\d+\.[a-z]+$", re.IGNORECASE)


def is_augmented(filename: str) -> bool:
    return filename.lower().startswith("aug_")


def source_stem(filename: str) -> str:
    """The original image a file was made from (itself, for an original)."""
    m = _AUG_RE.match(filename)
    if m:
        return m.group(1)
    return os.path.splitext(filename)[0]


def specimen_key(filename: str) -> str:
    """Physical specimen a scan belongs to. Falls back to the source stem."""
    stem = source_stem(filename)
    m = _SPECIMEN_RE.search(stem)
    return f"specimen-{int(m.group(1)):04d}" if m else f"file-{stem.lower()}"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_groups(items: list[dict]) -> dict[str, list[dict]]:
    """Group items by specimen, merging any groups that share a file hash.

    Each item needs 'file' and may carry 'sha256'. Returns {group_id: [items]}.
    """
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    first_with_hash: dict[str, str] = {}
    for it in items:
        key = specimen_key(it["file"])
        find(key)
        digest = it.get("sha256")
        if digest:
            if digest in first_with_hash:
                union(key, first_with_hash[digest])
            else:
                first_with_hash[digest] = key

    groups: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        groups[find(specimen_key(it["file"]))].append(it)
    return dict(groups)


def assign_splits(groups: dict[str, list[dict]],
                  fractions=DEFAULT_FRACTIONS, seed: int = 123) -> dict[str, str]:
    """Deal whole groups into splits, keeping each class near its target share.

    Deterministic for a given seed. Returns {group_id: split_name}.
    """
    if len(fractions) != len(SPLITS) or abs(sum(fractions) - 1) > 1e-6:
        raise ValueError("fractions must be three numbers that sum to 1")

    class_totals = Counter(it["label"] for g in groups.values() for it in g)
    target = {s: {c: n * f for c, n in class_totals.items()} for s, f in zip(SPLITS, fractions)}
    have = {s: Counter() for s in SPLITS}

    order = sorted(groups)
    random.Random(seed).shuffle(order)
    # Place the biggest groups first; ties keep the shuffled order.
    order.sort(key=lambda g: -len(groups[g]))

    assignment = {}
    for gid in order:
        counts = Counter(it["label"] for it in groups[gid])

        def deficit(split):
            # How far below target this split would still be, summed over the
            # group's classes, normalised so small classes are not ignored.
            return sum((target[split][c] - have[split][c]) / max(class_totals[c], 1) for c in counts)

        best = max(SPLITS, key=lambda s: (deficit(s), fractions[SPLITS.index(s)]))
        assignment[gid] = best
        have[best].update(counts)
    return assignment


def collect_originals(source_dir: str) -> list[dict]:
    items = []
    for label in sorted(os.listdir(source_dir)):
        class_dir = os.path.join(source_dir, label)
        if not os.path.isdir(class_dir):
            continue
        for name in sorted(os.listdir(class_dir)):
            if not name.lower().endswith(IMAGE_EXTS) or is_augmented(name):
                continue
            path = os.path.join(class_dir, name)
            items.append({"label": label, "file": name, "path": path, "sha256": sha256_file(path)})
    return items


def check_split(split_dir: str) -> list[str]:
    """Return a list of leakage problems in an on-disk split (empty = clean)."""
    problems = []
    seen = defaultdict(dict)  # kind -> key -> split
    for split in SPLITS:
        root = os.path.join(split_dir, split)
        if not os.path.isdir(root):
            problems.append(f"missing split folder: {root}")
            continue
        for label in sorted(os.listdir(root)):
            class_dir = os.path.join(root, label)
            if not os.path.isdir(class_dir):
                continue
            for name in sorted(os.listdir(class_dir)):
                if not name.lower().endswith(IMAGE_EXTS):
                    continue
                if is_augmented(name) and split != "train":
                    problems.append(f"augmented file outside train: {split}/{label}/{name}")
                keys = {"specimen": specimen_key(name), "source image": source_stem(name)}
                if not is_augmented(name):
                    keys["file hash"] = sha256_file(os.path.join(class_dir, name))
                for kind, key in keys.items():
                    other = seen[kind].setdefault(key, split)
                    if other != split:
                        problems.append(f"{kind} {key} is in both {other} and {split}")
    # One message per key is enough.
    return sorted(set(problems))


def write_split(items, assignment, groups, output_dir):
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    group_of = {id(it): gid for gid, members in groups.items() for it in members}
    rows = []
    for it in items:
        gid = group_of[id(it)]
        split = assignment[gid]
        dest_dir = os.path.join(output_dir, split, it["label"])
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copy2(it["path"], os.path.join(dest_dir, it["file"]))
        rows.append({"split": split, "label": it["label"], "file": it["file"], "group": gid, "sha256": it["sha256"]})
    with open(os.path.join(output_dir, "manifest.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["split", "label", "file", "group", "sha256"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["split"], r["label"], r["file"])))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", default=SOURCE_DIR)
    ap.add_argument("--output", default=OUTPUT_DIR)
    ap.add_argument("--fractions", type=float, nargs=3, default=DEFAULT_FRACTIONS, metavar=("TRAIN", "VAL", "TEST"))
    ap.add_argument("--seed", type=int, default=123)
    ap.add_argument("--manifest-copy", default=MANIFEST_COPY, help="also save manifest.csv here ('' to skip)")
    ap.add_argument("--check", action="store_true", help="only verify an existing split")
    args = ap.parse_args(argv)

    if not args.check:
        items = collect_originals(args.source)
        if not items:
            sys.exit(f"No original images found under {args.source}. Run prep_ballistics.py first "
                     "(and `git lfs pull` if the files are LFS pointers).")
        with open(items[0]["path"], "rb") as f:
            if f.read(40).startswith(b"version https://git-lfs"):
                sys.exit("Images are Git LFS pointer files. Run `git lfs pull` first.")

        skipped = sum(1 for label in os.listdir(args.source)
                      if os.path.isdir(os.path.join(args.source, label))
                      for n in os.listdir(os.path.join(args.source, label)) if is_augmented(n))
        if skipped:
            print(f"Ignoring {skipped} previously augmented aug_* files in {args.source}; "
                  "augmentation now runs on the training split only.")

        groups = build_groups(items)
        assignment = assign_splits(groups, args.fractions, args.seed)
        rows = write_split(items, assignment, groups, args.output)
        if args.manifest_copy:
            os.makedirs(os.path.dirname(args.manifest_copy) or ".", exist_ok=True)
            shutil.copy2(os.path.join(args.output, "manifest.csv"), args.manifest_copy)

        print(f"\n{len(items)} original images in {len(groups)} specimen groups -> {args.output}")
        table = Counter((r["split"], r["label"]) for r in rows)
        labels = sorted({r["label"] for r in rows})
        print(f"{'split':<6} " + " ".join(f"{l:>12}" for l in labels) + f" {'groups':>7}")
        for s in SPLITS:
            n_groups = sum(1 for g in assignment.values() if g == s)
            print(f"{s:<6} " + " ".join(f"{table[(s, l)]:>12}" for l in labels) + f" {n_groups:>7}")

    problems = check_split(args.output)
    if problems:
        print("\nLEAKAGE FOUND:")
        for p in problems[:50]:
            print("  -", p)
        sys.exit(1)
    print("\nLeakage check passed: no specimen, source image or file hash appears in more than one split.")


if __name__ == "__main__":
    main()
