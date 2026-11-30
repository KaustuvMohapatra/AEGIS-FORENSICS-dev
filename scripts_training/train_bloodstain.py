"""Train the bloodstain (blood vs non-blood) classifier and report held-out test accuracy.

    python scripts_pipeline/datasets.py fetch blood_cells malaria gi_bleeding wound ham10000 animals10
    python scripts_pipeline/build_dataset.py        # grouped train/val/test split + manifest.csv
    python scripts_training/train_bloodstain.py

The model is EfficientNetB0 (ImageNet weights, frozen) -> global average pool ->
Dropout(0.4) -> Dense(1, sigmoid). Because the base is frozen, every image is
embedded once (cached) and only the small head is trained, which makes CPU
training practical. The saved model is the full network, so the API loads it
exactly as before.

The output is P(blood). The API maps a score above 0.5 to
'Biological / Bloodstain Confirmed', so the label direction matches.

Images are loaded the same way the API loads them: PIL, RGB, resize to 224x224,
raw 0-255 pixels (EfficientNet does its own rescaling).

Validation is used for early stopping only. The test split is scored once and
written to scripts_evaluation/metric_reports/bloodstain_test_metrics.json,
broken down by source dataset, with two baselines that show how much of the
task is "which dataset does this picture look like".
"""

import argparse
import csv
import hashlib
import json
import math
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
import tensorflow as tf
from PIL import Image

IMAGE_SIZE = (224, 224)
THUMB = 8          # thumbnail side for the colour/layout baseline
SPLITS = ("train", "val", "test")


def wilson_interval(correct, total, z=1.96):
    if total == 0:
        return (0.0, 0.0)
    p = correct / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def load_image(path):
    """Same preprocessing as api/app.py: RGB, 224x224 (PIL default resampling), 0-255 floats."""
    with Image.open(path) as im:
        im = im.convert("RGB").resize(IMAGE_SIZE)
        arr = np.asarray(im, dtype=np.float32)
    thumb = np.asarray(Image.fromarray(arr.astype(np.uint8)).resize((THUMB, THUMB), Image.BILINEAR),
                       dtype=np.float32).ravel() / 255.0
    return arr, thumb


def read_manifest(data_dir):
    path = os.path.join(data_dir, "manifest.csv")
    if not os.path.exists(path):
        sys.exit(f"{path} not found. Run scripts_pipeline/build_dataset.py first.")
    rows = defaultdict(list)
    with open(path) as f:
        for r in csv.DictReader(f):
            r["path"] = os.path.join(data_dir, r["split"], r["label"], r["file"])
            rows[r["split"]].append(r)
    return rows


def embed(rows, base, cache_path, batch=128, workers=8):
    """Return (features, thumbnails) for rows, using/refreshing an on-disk cache."""
    key = hashlib.sha256("\n".join(r["sha256"] for r in rows).encode()).hexdigest()
    if os.path.exists(cache_path):
        z = np.load(cache_path)
        if str(z["key"]) == key:
            return z["features"], z["thumbs"]
    feats, thumbs = [], []
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(rows), batch):
            chunk = list(pool.map(load_image, [r["path"] for r in rows[start:start + batch]]))
            images = np.stack([c[0] for c in chunk])
            feats.append(base.predict_on_batch(images))
            thumbs.append(np.stack([c[1] for c in chunk]))
            done = min(start + batch, len(rows))
            if done % (batch * 20) == 0 or done == len(rows):
                print(f"    embedded {done}/{len(rows)}", flush=True)
    feats, thumbs = np.concatenate(feats).astype(np.float32), np.concatenate(thumbs).astype(np.float32)
    os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
    np.savez(cache_path, key=key, features=feats, thumbs=thumbs)
    return feats, thumbs


def build_head(dim, dropout=0.4):
    inp = tf.keras.Input(shape=(dim,))
    x = tf.keras.layers.Dropout(dropout)(inp)
    out = tf.keras.layers.Dense(1, activation="sigmoid", name="blood_prob")(x)
    return tf.keras.Model(inp, out)


def fit_binary(x_tr, y_tr, x_va, y_va, dropout, lr, epochs, seed):
    tf.keras.utils.set_random_seed(seed)
    n_pos, n_neg = int(y_tr.sum()), int(len(y_tr) - y_tr.sum())
    class_weight = {0: len(y_tr) / (2 * n_neg), 1: len(y_tr) / (2 * n_pos)}
    head = build_head(x_tr.shape[1], dropout)
    head.compile(optimizer=tf.keras.optimizers.Adam(lr), loss="binary_crossentropy", metrics=["accuracy"])
    head.fit(x_tr, y_tr, validation_data=(x_va, y_va), epochs=epochs, batch_size=256, verbose=2,
             class_weight=class_weight,
             callbacks=[tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)])
    return head


def summarise(y, p, rows):
    pred = (p > 0.5).astype(int)
    correct = int((pred == y).sum())
    lo, hi = wilson_interval(correct, len(y))
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    by_source = {}
    for src in sorted({r["source"] for r in rows}):
        for label in ("blood", "non_blood"):
            idx = [i for i, r in enumerate(rows) if r["source"] == src and r["label"] == label]
            if idx:
                c = int((pred[idx] == y[idx]).sum())
                by_source[f"{src} ({label})"] = {"correct": c, "total": len(idx), "accuracy": round(c / len(idx), 4)}
    return {
        "accuracy": round(correct / len(y), 4), "correct": correct, "total": len(y),
        "accuracy_95ci": [round(lo, 4), round(hi, 4)],
        "confusion": {"blood_as_blood": tp, "blood_as_non_blood": fn, "non_blood_as_blood": fp, "non_blood_as_non_blood": tn},
        "blood_recall": round(tp / max(tp + fn, 1), 4), "blood_precision": round(tp / max(tp + fp, 1), 4),
        "by_source": by_source,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Train the bloodstain classifier.")
    ap.add_argument("--data-dir", default="aegis_data/bloodstain_dataset")
    ap.add_argument("--model-out", default="models/blood_detector.keras")
    ap.add_argument("--report", default="scripts_evaluation/metric_reports/bloodstain_test_metrics.json")
    ap.add_argument("--cache-dir", default="aegis_data/.cache/bloodstain")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--seed", type=int, default=123)
    args = ap.parse_args(argv)

    tf.keras.utils.set_random_seed(args.seed)
    rows = read_manifest(args.data_dir)
    groups = {s: {r["group"] for r in rows[s]} for s in SPLITS}
    if (groups["train"] & groups["val"]) or (groups["train"] & groups["test"]) or (groups["val"] & groups["test"]):
        sys.exit("Refusing to train: an image group appears in more than one split.")
    for s in SPLITS:
        c = Counter(r["label"] for r in rows[s])
        print(f"{s:<5} blood {c['blood']:>6}  non_blood {c['non_blood']:>6}")

    print("\nEmbedding images with frozen EfficientNetB0 (cached)")
    base = tf.keras.applications.EfficientNetB0(include_top=False, weights="imagenet",
                                                input_shape=IMAGE_SIZE + (3,), pooling="avg")
    base.trainable = False
    data = {}
    for s in SPLITS:
        print(f"  {s}")
        f, t = embed(rows[s], base, os.path.join(args.cache_dir, f"{s}.npz"))
        y = np.array([1 if r["label"] == "blood" else 0 for r in rows[s]], dtype=np.float32)
        data[s] = (f, t, y)

    print("\nTraining the classification head")
    head = fit_binary(data["train"][0], data["train"][2], data["val"][0], data["val"][2],
                      dropout=0.4, lr=1e-3, epochs=args.epochs, seed=args.seed)

    # Full model = frozen base + trained head, saved for the API.
    inp = tf.keras.Input(shape=IMAGE_SIZE + (3,))
    x = base(inp, training=False)
    x = tf.keras.layers.Dropout(0.4)(x)
    out = tf.keras.layers.Dense(1, activation="sigmoid", name="blood_prob")(x)
    model = tf.keras.Model(inp, out)
    model.get_layer("blood_prob").set_weights(head.get_layer("blood_prob").get_weights())
    os.makedirs(os.path.dirname(args.model_out) or ".", exist_ok=True)
    model.save(args.model_out)

    # The saved model must agree with the head on real images.
    sample = rows["test"][:16]
    full = tf.keras.models.load_model(args.model_out).predict(np.stack([load_image(r["path"])[0] for r in sample]), verbose=0).ravel()
    via_head = head.predict(data["test"][0][:16], verbose=0).ravel()
    if not np.allclose(full, via_head, atol=1e-3):
        sys.exit(f"Saved model disagrees with the trained head (max diff {np.abs(full - via_head).max():.4f}).")

    print("\nScoring the held-out TEST split once")
    f_te, t_te, y_te = data["test"]
    p_te = head.predict(f_te, verbose=0).ravel()
    test = summarise(y_te, p_te, rows["test"])

    # Baseline 1: a linear model on an 8x8 colour thumbnail (no deep features at all).
    thumb_head = fit_binary(data["train"][1], data["train"][2], data["val"][1], data["val"][2],
                            dropout=0.0, lr=1e-2, epochs=args.epochs, seed=args.seed)
    thumb = summarise(y_te, thumb_head.predict(t_te, verbose=0).ravel(), rows["test"])
    # Baseline 2: predict the majority label of the image's source dataset (needs no pixels).
    src_label = {}
    for r in rows["train"]:
        src_label.setdefault(r["source"], Counter())[r["label"]] += 1
    p_src = np.array([1.0 if src_label[r["source"]].most_common(1)[0][0] == "blood" else 0.0 for r in rows["test"]])
    by_source_only = summarise(y_te, p_src, rows["test"])

    report = {
        "model": args.model_out,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "output": "sigmoid = P(blood); API maps > 0.5 to 'Biological / Bloodstain Confirmed'",
        "split": "70/15/15, grouped (malaria slide photo, BCCD source image), stratified by label and source, exact duplicates removed",
        "images": {s: dict(Counter(r["label"] for r in rows[s])) for s in SPLITS},
        "test": test,
        "baselines_on_test": {
            "linear_on_8x8_thumbnail": {k: thumb[k] for k in ("accuracy", "accuracy_95ci", "by_source")},
            "majority_label_of_source_dataset": {k: by_source_only[k] for k in ("accuracy", "correct", "total")},
        },
    }
    os.makedirs(os.path.dirname(args.report) or ".", exist_ok=True)
    with open(args.report, "w") as f:
        json.dump(report, f, indent=2)

    print(f"\nTest accuracy {test['correct']}/{test['total']} = {test['accuracy']:.4f} "
          f"(95% CI {test['accuracy_95ci'][0]:.4f}-{test['accuracy_95ci'][1]:.4f})")
    for k, v in test["by_source"].items():
        print(f"  {k:<26} {v['correct']:>5}/{v['total']:<5} {v['accuracy']:.3f}")
    print(f"Baseline, 8x8 thumbnail:        {thumb['accuracy']:.4f}")
    print(f"Baseline, source dataset only:  {by_source_only['accuracy']:.4f}")
    print(f"Report: {args.report}   Model: {args.model_out}")


if __name__ == "__main__":
    main()
