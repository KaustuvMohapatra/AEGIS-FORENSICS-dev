import os
import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import classification_report, confusion_matrix

#Model Details
MODELS_CONFIG = [
    {
        "name": "Ballistics",
        "model_path": "../models/aegis_ballistics_model.keras",
        # Held-out test split from scripts_pipeline/split_ballistics.py: grouped by
        # specimen and never augmented. The old random split of ballistics_ready
        # put augmented copies of every validation image into training.
        "data_dir": "../aegis_data/ballistics_split/test",
        "label_mode": "categorical",
        "split": None
    },
    {
        "name": "Damage",
        "model_path": "../models/aegis_damage_model_v3.keras",
        "data_dir": "../aegis_data/damage/data1a/validation",
        "label_mode": "categorical",
        "split": None #Already split by dataset creator
    },
    {
        "name": "Toolmarks",
        "model_path": "../models/aegis_toolmarks_model.keras",
        "data_dir": "../aegis_data/toolmarks/NEU-DET/validation/images", 
        "label_mode": "categorical",
        "split": None #Already split by dataset creator
    },
    {
        "name": "Bloodstain",
        "model_path": "../models/blood_detector.keras",
        # Held-out test split written by scripts_pipeline/build_dataset.py (grouped,
        # de-duplicated). The model outputs P(blood); folders sort as
        # [blood, non_blood], so a score above 0.5 means class index 0.
        "data_dir": "../aegis_data/bloodstain_dataset/test",
        "label_mode": "binary",
        "positive_index": 0,
        "split": None
    }
]

IMAGE_SIZE = (224, 224)
BATCH_SIZE = 32

os.makedirs("metric_reports", exist_ok=True)


#BATCH EVALUATION LOOP
for config in MODELS_CONFIG:
    model_name = config["name"]
    print(f"\n{'='*50}")
    print(f" INITIATING PIPELINE FOR: {model_name.upper()}")
    print(f"{'='*50}")

    if not os.path.exists(config["model_path"]) or not os.path.exists(config["data_dir"]):
        print(f"[ERROR] Skipping {model_name}. Files or directories not found.")
        continue

    print(f"Loading Model:{config['model_path']}...")
    model = tf.keras.models.load_model(config["model_path"])
    print(f"Loading Data from:{config['data_dir']}...")
    
 
    val_dataset = tf.keras.utils.image_dataset_from_directory(
        config["data_dir"], shuffle=False,
        image_size=IMAGE_SIZE, batch_size=BATCH_SIZE, label_mode=config["label_mode"]
    )

    class_names = val_dataset.class_names
    print(f"Detected Classes: {class_names}")
    y_true = []
    y_pred = []

    print(f"Running for {model_name}.")
    for images, labels in val_dataset:
        labels = np.asarray(labels)
        raw_preds = model.predict(images, verbose=0)
        if config["label_mode"] == "categorical":
            y_true.extend(np.argmax(labels, axis=1))
            y_pred.extend(np.argmax(raw_preds, axis=1))
        elif config["label_mode"] == "binary":
            y_true.extend(labels.astype(int).flatten())
            pos = config.get("positive_index", 1)   # which class a score above 0.5 means
            y_pred.extend(np.where(raw_preds.flatten() > 0.5, pos, 1 - pos))

    unique_labels = list(range(len(class_names)))
    print(f"\n{model_name.upper()} CLASSIFICATION REPORT ")
    print(classification_report(y_true, y_pred, target_names=class_names, labels=unique_labels, zero_division=0))
    print(f"Generating Confusion Matrix Graphic for {model_name}...")
    cm = confusion_matrix(y_true, y_pred, labels=unique_labels)

    plt.figure(figsize=(10, 8))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=class_names, yticklabels=class_names)
    plt.title(f'Aegis Core: {model_name} Confusion Matrix', pad=20, fontsize=16)
    plt.ylabel('Actual Forensic Class', fontsize=12)
    plt.xlabel('Predicted Class', fontsize=12)
    plt.tight_layout()

    output_filename = f"metric_reports/{model_name.lower()}_confusion_matrix.png"
    plt.savefig(output_filename, dpi=300)
    plt.close()
    print(f"Saved metric image to: {output_filename}")

    tf.keras.backend.clear_session()
    print(f"Memory cleared. Ready for next module.")

print("\nALL DIAGNOSTIC REPORTS GENERATED SUCCESSFULLY!")