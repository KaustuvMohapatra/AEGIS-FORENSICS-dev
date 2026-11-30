"""Train the ballistics classifier on a leakage-free split and report test accuracy.

Pipeline (run from the repository root):

    python scripts_pipeline/prep_ballistics.py     # Excel labels -> ballistics_ready/<class>
    python scripts_pipeline/split_ballistics.py    # grouped train/val/test split of the originals
    python scripts_pipeline/expand_ballistics.py   # optional: augment the TRAIN split only
    python scripts_training/train_ballistics.py

Validation is used for early stopping and checkpoint selection only. The test
split is touched once, at the end, and its numbers are written to
scripts_evaluation/metric_reports/ballistics_test_metrics.json.
"""

import argparse
import json
import math
import os
import sys
from collections import Counter
from datetime import datetime, timezone

import numpy as np
import tensorflow as tf
from tensorflow.keras import regularizers
from tensorflow.keras.applications import EfficientNetB0
from tensorflow.keras.callbacks import EarlyStopping, ModelCheckpoint, ReduceLROnPlateau
from tensorflow.keras.layers import Dense, Dropout, GlobalAveragePooling2D
from tensorflow.keras.models import Model

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts_pipeline"))
from split_ballistics import OUTPUT_DIR, check_split, is_augmented  # noqa: E402

IMAGE_SIZE = (224, 224)


def wilson_interval(correct, total, z=1.96):
    """95% confidence interval for an accuracy measured on `total` samples."""
    if total == 0:
        return (0.0, 0.0)
    p = correct / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def load_split(data_dir, split, shuffle, batch_size, seed):
    return tf.keras.utils.image_dataset_from_directory(
        os.path.join(data_dir, split), image_size=IMAGE_SIZE, batch_size=batch_size,
        label_mode="categorical", shuffle=shuffle, seed=seed,
    )


def count_images(data_dir, split, class_names):
    counts = {}
    for c in class_names:
        names = os.listdir(os.path.join(data_dir, split, c))
        counts[c] = {"original": sum(not is_augmented(n) for n in names),
                     "augmented": sum(is_augmented(n) for n in names)}
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description="Train the ballistics classifier.")
    ap.add_argument("--data-dir", default=OUTPUT_DIR)
    ap.add_argument("--model-out", default="aegis_ballistics_model.keras")
    ap.add_argument("--report", default="scripts_evaluation/metric_reports/ballistics_test_metrics.json")
    ap.add_argument("--head-epochs", type=int, default=10)
    ap.add_argument("--finetune-epochs", type=int, default=20)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--seed", type=int, default=123)
    args = ap.parse_args(argv)

    tf.keras.utils.set_random_seed(args.seed)

    problems = check_split(args.data_dir)
    if problems:
        print("Refusing to train: the split leaks between train/val/test.")
        for p in problems[:20]:
            print("  -", p)
        sys.exit(1)

    print("Loading ballistics data")
    train_ds = load_split(args.data_dir, "train", True, args.batch_size, args.seed)
    val_ds = load_split(args.data_dir, "val", False, args.batch_size, args.seed)
    test_ds = load_split(args.data_dir, "test", False, args.batch_size, args.seed)
    class_names = train_ds.class_names
    if val_ds.class_names != class_names or test_ds.class_names != class_names:
        sys.exit(f"Class folders differ between splits: {class_names} / {val_ds.class_names} / {test_ds.class_names}")
    num_classes = len(class_names)
    print(f"Classes: {class_names}")

    # Balance the loss: Breech_Face has roughly twice as many images as Firing_Pin.
    train_counts = Counter()
    for c_idx, c in enumerate(class_names):
        train_counts[c_idx] = len(os.listdir(os.path.join(args.data_dir, "train", c)))
    total = sum(train_counts.values())
    class_weight = {i: total / (num_classes * n) for i, n in train_counts.items()}
    print(f"Class weights: { {class_names[i]: round(w, 3) for i, w in class_weight.items()} }")

    # Decoding 2592x1944 PNGs is the slow part; cache the resized tensors.
    autotune = tf.data.AUTOTUNE
    train_ds = train_ds.cache().shuffle(1000, seed=args.seed).prefetch(autotune)
    val_ds = val_ds.cache().prefetch(autotune)
    test_ds = test_ds.cache().prefetch(autotune)

    print("Building two-phase EfficientNetB0")
    base_model = EfficientNetB0(input_shape=IMAGE_SIZE + (3,), include_top=False, weights="imagenet")
    base_model.trainable = False
    inputs = tf.keras.Input(shape=IMAGE_SIZE + (3,))
    x = base_model(inputs, training=False)
    x = GlobalAveragePooling2D()(x)
    x = Dropout(0.5)(x)
    outputs = Dense(num_classes, activation="softmax", kernel_regularizer=regularizers.l2(0.01))(x)
    model = Model(inputs=inputs, outputs=outputs)

    print("\nPHASE 1: training the classification head")
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="categorical_crossentropy", metrics=["accuracy"])
    model.fit(train_ds, validation_data=val_ds, epochs=args.head_epochs, class_weight=class_weight)

    print("\nPHASE 2: fine-tuning the top 10 layers")
    base_model.trainable = True
    for layer in base_model.layers[:-10]:
        layer.trainable = False
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-5), loss="categorical_crossentropy", metrics=["accuracy"])
    callbacks = [
        # With a small validation set accuracy saturates quickly; select on loss.
        ModelCheckpoint(args.model_out, save_best_only=True, monitor="val_loss", mode="min", verbose=1),
        ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=2, min_lr=1e-7, verbose=1),
        EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True, verbose=1),
    ]
    model.fit(train_ds, validation_data=val_ds, epochs=args.finetune_epochs,
              callbacks=callbacks, class_weight=class_weight)
    model.save(args.model_out)  # EarlyStopping restored the best weights

    print("\nEvaluating once on the held-out TEST split")
    y_true, y_pred = [], []
    for images, labels in test_ds:
        y_true.extend(np.argmax(labels.numpy(), axis=1))
        y_pred.extend(np.argmax(model.predict(images, verbose=0), axis=1))
    y_true, y_pred = np.array(y_true), np.array(y_pred)
    correct = int((y_true == y_pred).sum())
    n = len(y_true)
    lo, hi = wilson_interval(correct, n)
    cm = tf.math.confusion_matrix(y_true, y_pred, num_classes=num_classes).numpy().tolist()
    per_class = {
        c: {"support": int((y_true == i).sum()),
            "recall": float(((y_pred == i) & (y_true == i)).sum() / max((y_true == i).sum(), 1))}
        for i, c in enumerate(class_names)
    }

    report = {
        "model": args.model_out,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "split": "grouped by specimen, augmentation applied to train only",
        "classes": class_names,
        "images": {s: count_images(args.data_dir, s, class_names) for s in ("train", "val", "test")},
        "test": {
            "accuracy": correct / n if n else None,
            "correct": correct,
            "total": n,
            "accuracy_95ci": [round(lo, 4), round(hi, 4)],
            "confusion_matrix": cm,
            "per_class": per_class,
        },
    }
    os.makedirs(os.path.dirname(args.report) or ".", exist_ok=True)
    with open(args.report, "w") as f:
        json.dump(report, f, indent=2)
    print(f"Test accuracy: {correct}/{n} = {correct / n:.3f} (95% CI {lo:.3f}-{hi:.3f})")
    print(f"Report written to {args.report}; model saved as {args.model_out}")


if __name__ == "__main__":
    main()
