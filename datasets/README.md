# Datasets

The training data lives **outside git**. This folder holds what git is good at: a
small registry of where each dataset comes from, and a manifest with the size and
SHA-256 of every file, so any copy can be checked byte for byte.

```
datasets/
├── registry.json        # source, licence and (optional) mirror archive for each dataset
└── manifests/<id>.csv.gz  # path,size,sha256 for every file (116,467 files, 6.3 GB)
```

## Quick start

```bash
python scripts_pipeline/datasets.py status          # what you have locally
python scripts_pipeline/datasets.py fetch           # download every dataset that has a mirror
python scripts_pipeline/datasets.py verify --hash   # check every file's SHA-256
python scripts_pipeline/build_dataset.py            # rebuild the bloodstain training corpus
```

Fetching only extracts files that the manifest lists, inside that dataset's own folder,
and only after the archive's SHA-256 matches the registry. Datasets with no mirror yet
print their original source instead, and `fetch --from-git` restores them from the
last upstream commit that still had them in git (requires Git LFS and LFS bandwidth).

## Raw datasets

| id | folder under `aegis_data/` | files | size | origin | licence (unconfirmed) |
|----|----|---:|---:|----|----|
| `ballistics` | `ballistics/` | 274 | 686 MB | [NIST NBTRD](https://tsapps.nist.gov/NRBTD) | U.S. Government work (NIST); check NBTRD terms |
| `damage` | `damage/` | 2,300 | 124 MB | [Kaggle](https://www.kaggle.com/datasets/anujms/car-damage-detection) | unknown |
| `toolmarks` | `toolmarks/` | 3,600 | 27 MB | [Kaggle](https://www.kaggle.com/datasets/kaustubhdikshit/neu-surface-defect-database) | academic use; redistribution unclear |
| `blood_cells` | `bloodstain/blood/blood_cell/` | 13,226 | 108 MB | [Kaggle](https://www.kaggle.com/datasets/paultimothymooney/blood-cells) | MIT (BCCD) |
| `malaria` | `bloodstain/blood/malaria_blood/` | 55,120 | 669 MB | [Kaggle](https://www.kaggle.com/datasets/iarunava/cell-images-for-detecting-malaria) | U.S. NLM public data |
| `gi_bleeding` | `bloodstain/blood/gastrointestinal_bleeding/` | 226 | 804 MB | [Mendeley Data](https://data.mendeley.com/datasets/8pbbjf274w/1) | see the record |
| `wound` | `bloodstain/blood/wound/` | 5,521 | 682 MB | not recorded | unknown |
| `ham10000` | `bloodstain/non_blood/animal_img/` | 10,020 | 2.7 GB | [Harvard Dataverse](https://doi.org/10.7910/DVN/DBW86T) | CC BY-NC 4.0 |
| `animals10` | `bloodstain/non_blood/skin_cancer/` | 26,180 | 586 MB | [Kaggle](https://www.kaggle.com/datasets/alessiocorrado99/animals10) | GPL-2.0 |

Origins were inferred from folder layouts and file counts; the repo never recorded them.
Licences are best-known values, all marked `"confirmed": false` in the registry. Check
each one before publishing a mirror.

The two `non_blood` folder names are swapped relative to their contents (`animal_img`
holds HAM10000 skin-lesion images; `skin_cancer` holds Animals-10). The folders are left
as they are so existing paths keep working.

**Derived folders are never hosted.** They are rebuilt from the raw data:

| folder | rebuilt by |
|----|----|
| `bloodstain_dataset/` | `scripts_pipeline/build_dataset.py` |
| `ballistics_ready/` | `scripts_pipeline/prep_ballistics.py` |
| `ballistics_split/` | `scripts_pipeline/split_ballistics.py`, then `expand_ballistics.py` |

## Why the data left git

When the data was tracked in git, a full checkout came to about 13 GB:

* 6.3 GB of raw datasets, mostly in Git LFS;
* 6.4 GB of *derived* copies, also in LFS (`bloodstain_dataset/` 4.4 GB and
  `ballistics_ready/` 2.0 GB);
* about 1.6 GB stored as ordinary git objects rather than LFS (the NIST scans, car damage,
  toolmarks and the GI-bleeding images), which every clone downloads in full.

That is well beyond GitHub's free LFS storage and bandwidth allowance, and a fresh clone
without `git lfs pull` held 200k+ pointer files that the training scripts could not read.

Removing `aegis_data/` from the current tree stops new data from landing in git. It does
**not** shrink existing history: the `.git` folder is still about 1.6 GB. Shrinking it
means rewriting history (for example `git filter-repo --path aegis_data --invert-paths`),
force-pushing, and having everyone re-clone. Coordinate that with the upstream owner; it
has not been done.

## Hosting a mirror

The registry supports one archive per dataset (`mirror.url`, `sha256`, `bytes`). To
publish:

```bash
# On a machine with the real files (after `git lfs pull` or a verified fetch):
python scripts_pipeline/datasets.py package --out dist/ \
    --url-prefix https://huggingface.co/datasets/<owner>/aegis-datasets/resolve/main
# upload dist/*.tar.gz to that location, then commit datasets/registry.json
```

Archives are reproducible: packaging the same files twice gives byte-identical output.

Where to host:

* **Hugging Face dataset repo (recommended).** Free, versioned, no practical size
  limit for these archives, and it can be **private**. For a private repo, set
  `AEGIS_DATA_TOKEN` to a read token. It is sent only to `huggingface.co`
  (override with `AEGIS_DATA_TOKEN_HOST`) and never forwarded on redirects.
* **Zenodo.** Free, gives a DOI, up to 50 GB, but public only. Use it only for datasets
  whose licence allows redistribution.
* **GitHub Releases.** Each file must be under 2 GiB, so `ham10000` (2.7 GB) would need
  splitting.

Several of these datasets have unknown or non-commercial licences, so keep any mirror
**private** unless a dataset's licence is confirmed to allow redistribution. Anyone can
still rebuild from the original sources above.

## Data problems found while building the manifests

* **Malaria images are all duplicated.** The download contains the same 27,558 images
  twice (`cell_images/` and `cell_images/cell_images/`). In the old `bloodstain_dataset`,
  27,613 of 70,205 "blood" images (39%) were exact duplicates, so copies of one image could
  sit on both sides of the train/validation split. `build_dataset.py` now removes
  duplicates by SHA-256.
* **GI-bleeding images were never used.** The old `build_dataset.py` looked for
  `gastrointestinal_bleeding/Lesion`, but the images are one level deeper, and they are
  `.bmp` files, which it did not accept, so all 226 were silently skipped. Fixed. They come
  from only 11 patient exams, and the split now keeps each exam together.
* **Car damage:** 13 exact duplicate pairs, 3 of them across `training/` and `validation/`
  (out of 460 validation images).
* **Toolmarks:** one duplicate pair inside `train/patches`.

The bloodstain model has been retrained on the rebuilt corpus; see
`scripts_evaluation/metric_reports/bloodstain_test_metrics.json`.
