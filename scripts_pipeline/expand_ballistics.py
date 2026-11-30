"""Offline augmentation for the ballistics TRAINING split only.

Run split_ballistics.py first. Augmented copies are written next to their
source image as aug_<source>_<n>_<random>.jpg, but only inside
aegis_data/ballistics_split/train. Validation and test images are never
augmented, so no copy of an evaluation image can end up in training.

Re-running is safe: existing aug_* files are removed first and are never used
as sources themselves.
"""

import os
import sys

import numpy as np
import tensorflow as tf
from tensorflow.keras.preprocessing.image import ImageDataGenerator, img_to_array, load_img

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from split_ballistics import OUTPUT_DIR, check_split, is_augmented  # noqa: E402

SOURCE_DIR = os.path.join(OUTPUT_DIR, "train")
MULTIPLIER = 10  # augmented copies per original
SEED = 123

if not os.path.isdir(SOURCE_DIR):
    sys.exit(f"{SOURCE_DIR} not found. Run scripts_pipeline/split_ballistics.py first.")

print("Initializing Data Expansion Pipeline (training split only)")
np.random.seed(SEED)
tf.random.set_seed(SEED)

# Rotation and lighting dominate: casing marks look very different under
# different microscope lights and orientations.
datagen = ImageDataGenerator(
    rotation_range=360,
    brightness_range=[0.5, 1.5],
    zoom_range=[0.8, 1.2],
    horizontal_flip=True,
    vertical_flip=True,
    fill_mode="nearest",
)

total_generated = 0
for class_name in sorted(os.listdir(SOURCE_DIR)):
    class_path = os.path.join(SOURCE_DIR, class_name)
    if not os.path.isdir(class_path):
        continue
    names = sorted(os.listdir(class_path))
    stale = [n for n in names if is_augmented(n)]
    for n in stale:
        os.remove(os.path.join(class_path, n))
    images = [n for n in names if n.lower().endswith((".png", ".jpg", ".jpeg")) and not is_augmented(n)]
    print(f"Processing '{class_name}': {len(images)} originals"
          + (f" (removed {len(stale)} old augmented files)" if stale else ""))

    for img_name in images:
        try:
            x = img_to_array(load_img(os.path.join(class_path, img_name)))
            x = x.reshape((1,) + x.shape)
            stem = os.path.splitext(img_name)[0]
            for i, _ in enumerate(datagen.flow(x, batch_size=1, seed=SEED + total_generated,
                                               save_to_dir=class_path, save_prefix=f"aug_{stem}",
                                               save_format="jpg"), start=1):
                total_generated += 1
                if i >= MULTIPLIER:
                    break
        except Exception as e:
            print(f"Error processing {img_name}: {e}")

print(f"\nExpansion complete: generated {total_generated} synthetic training images.")

problems = check_split(OUTPUT_DIR)
if problems:
    print("LEAKAGE FOUND after augmentation:")
    for p in problems[:20]:
        print("  -", p)
    sys.exit(1)
print("Leakage check passed.")
