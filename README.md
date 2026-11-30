# AEGIS-FORENSICS
### * AI-Powered Evidence Guard & Identification System *

<div align="center">

![Version](https://img.shields.io/badge/version-7.0-00ffb4?style=for-the-badge&labelColor=04080f)
![Stack](https://img.shields.io/badge/stack-React%20%2B%20FastAPI-a855f7?style=for-the-badge&labelColor=04080f)
![AI](https://img.shields.io/badge/AI-EfficientNetB0%20%2B%20FaceNet-ff4d4d?style=for-the-badge&labelColor=04080f)
![License](https://img.shields.io/badge/license-Academic-f59e0b?style=for-the-badge&labelColor=04080f)

**A high-integrity, full-stack forensic intelligence platform that automates evidence classification, suspect identification with cryptographic chain-of-custody sealing.**

*Inspired by the defense-tech aesthetics of Palantir, Anduril, and Axiom.*

</div>

---

## Table of Contents

1. [System Overview](#-system-overview)
2. [Key Features](#-key-features)
3. [Architecture](#-architecture)
4. [Directory Structure](#-directory-structure)
5. [Installation & Setup](#-installation--setup)
6. [Backend — Aegis Core](#-backend--aegis-core)
   - [Forensic AI Modules](#forensic-ai-modules)
   - [Data Engineering Pipelines](#data-engineering-pipelines)
   - [API Endpoints](#api-endpoints)
   - [Cryptographic Integrity System](#cryptographic-integrity-system)
7. [Frontend — Aegis UI](#-frontend--aegis-ui)
   - [Page Architecture](#page-architecture)
   - [Component Library](#component-library)
   - [State & Data Flow](#state--data-flow)
   - [Design System](#design-system)
8. [Forensic Workflow](#-forensic-workflow)
9. [Suspect Verification System](#-suspect-verification-system)
10. [Evidence Integrity Verification](#-evidence-integrity-verification)
11. [Academic Defense Notes](#-academic-defense-notes)
12. [Roadmap](#-roadmap)

---

## System Overview

AEGIS-Forensics bridges the gap between raw crime-scene data and actionable intelligence. It is a purpose-built forensic platform with three core pillars:

| Pillar | What it does |
|--------|-------------|
| **AI Classification** | Automatically classifies forensic evidence across 4 domains using EfficientNetB0 CNNs |
| **Biometric Identification** | Performs 1-to-1 and 1-to-many suspect matching using FaceNet (128-D embeddings) via DeepFace |
| **Chain of Custody** | SHA-256 hashes every file at capture time, seals it to a SQLite ledger, and can re-verify integrity on demand |

Every action an officer takes — upload, classify, identify, verify — is recorded in a tamper-evident, hash-chained `ledger.db` with a UTC timestamp, badge ID, case number, GPS and cryptographic hash.

---

## Key Features

- **4 AI Forensic Modules** — Blood, Ballistics, Vehicle Damage, Microscopic Toolmarks
- **FaceNet Suspect Identification** — 128-dimensional embedding comparison with euclidean distance scoring
- **1-to-1 Biometric Verification** — Confirms or denies a specific suspect's identity against a probe image
- **SHA-256 Evidence Sealing** — Every uploaded file is fingerprinted at the moment of capture
- **Live Integrity Checker** — Re-hashes files on demand and flags any mismatch as TAMPERED
- **Batch Case Audit** — Verifies every evidence file in a case in one click
- **Hash-Chained SQLite Ledger** — Every record is sealed with SHA-256 over its contents and the previous record's seal, so edits, deletions and reordering are detectable
- **Dynamic Case Analysis** — Aggregates all records for a case before reconstruction and sealing
- **Defense-Tech UI** — Physics-based animations, scanline overlays, glitch text, HUD aesthetics

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        AEGIS-FORENSICS                          │
│                                                                 │
│  ┌──────────────────────┐      ┌─────────────────────────────┐  │
│  │   React + Vite UI    │      │    FastAPI Backend (Python)  │  │
│  │                      │◄────►│                             │  │
│  │  CapturePage         │ HTTP │  /analyze      (Keras CNN)  │  │
│  │  AnalysisPage        │ REST │  /analyze-face (DeepFace)   │  │
│  │  EvidencePage        │      │  /verify-suspect (FaceNet)  │  │
│  │  VerifyPage          │      │  /verify-evidence-integrity  │  │
│  │  Dashboard           │      │  /verify-case-integrity     │  │
│  └──────────────────────┘      │  /get-ledger                │  │
│                                │  /list-suspects             │  │
│                                └────────────┬────────────────┘  │
│                                             │                   │
│              ┌──────────────────────────────┼────────────────┐  │
│              │           Data Layer         │                │  │
│              │                             ▼                 │  │
│              │  ┌─────────────┐  ┌──────────────────────┐   │  │
│              │  │  ledger.db  │  │  EfficientNetB0       │   │  │
│              │  │  (SQLite)   │  │  .keras model files   │   │  │
│              │  └─────────────┘  └──────────────────────┘   │  │
│              │  ┌─────────────┐  ┌──────────────────────┐   │  │
│              │  │  uploads/   │  │  suspect_database/   │   │  │
│              │  │  (images)   │  │  (watchlist JPGs)    │   │  │
│              │  └─────────────┘  └──────────────────────┘   │  │
│              └──────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Frontend** | React 18, Vite, Framer Motion | UI, routing, animations |
| **Styling** | Tailwind CSS, Lucide Icons | Design tokens, utility classes, icons |
| **Backend** | FastAPI, Python 3.10+ | API routing, file handling, model inference |
| **AI — Classification** | TensorFlow, EfficientNetB0 | Evidence type classification |
| **AI — Biometrics** | DeepFace, FaceNet | Facial recognition and verification |
| **Image Processing** | Pillow (PIL), OpenCV | Preprocessing, tensor preparation |
| **Database** | SQLite (`ledger.db`) | Hash-chained, tamper-evident evidence ledger |
| **Crypto** | Python `hashlib` SHA-256 | Evidence fingerprinting |

---

## Directory Structure

```
AEGIS-FORENSIC/
│
├── api/
│   └── app.py                       # FastAPI core — all endpoints, model loading, DB
│
├── models/
│   ├── aegis_damage_model_v3.keras  # Vehicle damage binary classifier
│   ├── aegis_toolmarks_model.keras  # Microscopic toolmarks 6-class classifier
│   ├── aegis_ballistics_model.keras # Ballistics 2-class classifier
│   └── blood_detector.keras         # Bloodstain binary classifier
│
├── suspect_database/
│   └── Jeffrey_Epstein.jpg          # Watchlist — filename = identity label
│
├── uploads/                         # Persisted evidence images (served via /uploads)
├── datasets/                        # Dataset registry + per-file SHA-256 manifests (data itself is not in git)
├── aegis_data/                      # Training data, fetched locally (git-ignored)
├── ledger.db                        # SQLite hash-chained evidence ledger
│
├── scripts_pipeline/                # Data engineering & dataset preparation
├── scripts_training/                # Model architecture & training scripts
├── scripts_evaluation/              # Validation metrics & evaluation scripts
├── test_images/                     # Sample images for trying the app (not an evaluation set)
│   ├── ballistics/
│   ├── damage_toolmark/
│   ├── forensic/
│   └── suspect/
│
└── aegis_front/                     # React + Vite frontend
    ├── src/
    │   ├── App.jsx                  # Root router
    │   ├── components/
    │   │   ├── AnimatedUploadZone.jsx
    │   │   ├── LedgerSealVisualizer.jsx
    │   │   ├── CrimeSceneMap.jsx
    │   │   ├── EvidenceTable.jsx
    │   │   ├── HyperspeedBackground.jsx
    │   │   ├── LetterGlitchHash.jsx
    │   │   ├── PhaseTimeline.jsx
    │   │   ├── ResultsPanel.jsx
    │   │   ├── StatsBar.jsx
    │   │   ├── TiltedEvidenceCard.jsx
    │   │   └── TopNav.jsx
    │   ├── hooks/
    │   │   └── useEvidenceStore.js  # Zustand/custom hook — ledger sync
    │   ├── pages/
    │   │   ├── CapturePage.jsx      # Upload, module selection, AI inference
    │   │   ├── AnalysisPage.jsx     # Case-level reconstruction + sealing
    │   │   ├── EvidencePage.jsx     # Live evidence ledger with tamper alerts
    │   │   ├── VerifyPage.jsx       # Suspect verification + integrity checker
    │   │   └── Dashboard.jsx        # System overview and case stats
    │   └── utils/
    │       ├── api.js               # Full-stack fetch bridge
    │       └── format.js            # Status / coordinate formatting
    ├── package.json
    ├── tailwind.config.js
    └── vite.config.js
```

---

## Installation & Setup

### Prerequisites

- **Python 3.10+**
- **Node.js 20.19+ or 22.12+** (required by Vite 8)
- **Git**

### Step 1 — Clone

```bash
git clone https://github.com/its-shreyaDEV/AEGIS-FORENSICS.git
cd AEGIS-FORENSICS
```

### Step 2 — Backend

```bash
# Create and activate virtual environment
python -m venv venv

# Windows
venv\Scripts\activate
# Mac / Linux
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the API server
uvicorn api.app:app --reload --port 10000
```

> API will be live at `http://localhost:10000`
> Interactive docs at `http://localhost:10000/docs`

### Step 3 — Frontend

```bash
cd aegis_front
npm install
npm run dev
```

> UI will be live at `http://localhost:5173`
>
> The UI talks to the API at `http://127.0.0.1:10000` by default. To point it somewhere else
> (e.g. a deployed backend), copy `aegis_front/.env.example` to `aegis_front/.env.local`
> and set `VITE_API_BASE_URL`.

### Configuration (optional)

| Variable | Default | Purpose |
|----------|---------|---------|
| `AEGIS_DB_PATH` | `./ledger.db` | SQLite ledger location |
| `AEGIS_UPLOAD_DIR` | `./uploads` | Where evidence files are stored |
| `AEGIS_SUSPECT_DIR` | `./suspect_database` | Watchlist images |
| `AEGIS_MODEL_DIR` | `./models` | `.keras` model files |
| `AEGIS_MAX_UPLOAD_MB` | `20` | Upload size limit |
| `AEGIS_FACENET_THRESHOLD` | `0.80` | Match threshold for `/analyze-face` (DeepFace's default for FaceNet + L2) |
| `AEGIS_CORS_ORIGINS` | `*` | Comma-separated allowed frontend origins; set this in production |
| `VITE_API_BASE_URL` (frontend) | `http://127.0.0.1:10000` | Backend URL used by the UI |

> The `.keras` models and several images in `test_images/` are stored with **Git LFS**. Run
> `git lfs install && git lfs pull` after cloning, otherwise they're small text pointer files and the
> models report as offline.

> **Training data is not in the repository.** You only need it to retrain or evaluate models,
> not to run the app. See [`datasets/README.md`](datasets/README.md):
> `python scripts_pipeline/datasets.py status`, then `fetch` and `verify --hash`.

### Running the tests

The backend tests stub out TensorFlow, DeepFace and OpenCV, so they run in seconds without the models:

```bash
pip install -r requirements-dev.txt
pytest
```

### Step 4 — Add Suspects to Watchlist

Drop JPEG/PNG images into `suspect_database/`. The **filename becomes the identity label**.

```
suspect_database/
├── John_Doe.jpg          → identified as "JOHN DOE"
└── Jane_Smith.png        → identified as "JANE SMITH"
```

No retraining needed — DeepFace reads the folder at inference time.

---

## Backend — Aegis Core

### Forensic AI Modules

All modules are built on **EfficientNetB0** with transfer learning. Models are loaded into RAM at server startup via FastAPI's `@asynccontextmanager` lifespan for zero-latency inference.

#### Module 1 — Biological / Bloodstain Detector

| Property | Value |
|----------|-------|
| **Output** | Binary (Sigmoid) = P(blood) |
| **Accuracy** | 99.78% on a held-out, grouped test split (11,828 / 11,854; 95% CI 99.68–99.85%), but only 16/36 on the one test where both classes look alike (GI endoscopy). See the caveat below |
| **Classes** | `Non-Biological / Background` · `Biological / Bloodstain Confirmed` |
| **Dataset** | 79,010 unique images from six source datasets (blood: blood-cell smears, malaria cells, wounds, GI-bleeding frames; non-blood: HAM10000 skin lesions, Animals-10, normal GI frames). Split 70/15/15 by group (slide photo, source image, endoscopy exam), stratified by source |
| **Training** | Frozen EfficientNetB0 (ImageNet) + Dropout + sigmoid head, class-weighted; embeddings cached so it trains on a CPU in ~16 min (`scripts_training/train_bloodstain.py`) |
| **Caveat** | Almost every source dataset contains only one class, so the label is nearly a function of *which dataset* an image came from: predicting each image's label from its source alone scores 99.80%, slightly above the model. It recognises microscopy, wound photos, skin lesions and animals, not blood. A real bloodstain detector needs blood and non-blood examples from the same kind of scene (e.g. stained vs. clean fabric, floors, tools) |

#### Module 2 — Ballistics / Casing Classifier

| Property | Value |
|----------|-------|
| **Output** | Categorical (Softmax, 2-class) |
| **Accuracy** | 39/39 on a held-out test split (95% CI 91–100%), grouped by specimen — see the caveat below |
| **Classes** | `Breech_Face` · `Firing_Pin` |
| **Dataset** | 273 original scans of 91 cartridge cases, split 70/15/15 by specimen; training split augmented ×10 |
| **Key challenge** | Only 273 images. Offline augmentation (rotation, lighting, zoom, flips) is applied to the training split only, after a grouped split, so no evaluation image or its casing is ever seen in training. Two-phase fine-tuning at `1e-5`. |
| **Caveat** | The two classes are two *imaging modes* of the same casings, and a logistic regression on just the mean and standard deviation of the pixels also scores 39/39. The model tells a breech-face scan from a firing-pin scan; it does not compare or identify firearms. |

#### Module 3 — Vehicle Damage Classifier

| Property | Value |
|----------|-------|
| **Output** | Categorical (Softmax, 2-class) |
| **Accuracy** | ~90% on validation set |
| **Classes** | `00-damage` · `01-whole` |
| **Key challenge** | Model was memorizing car make/model rather than damage patterns. Fixed with aggressive in-memory augmentation (flips, rotations, zooms) to force the network to learn structural deformation, not vehicle identity. |

#### Module 4 — Microscopic Toolmarks

| Property | Value |
|----------|-------|
| **Output** | Categorical (Softmax, 6-class) |
| **Accuracy** | ~94% on validation set |
| **Classes** | `crazing` · `inclusion` · `patches` · `pitted_surface` · `rolled-in_scale` · `scratches` |
| **Key challenge** | Laboratory microscope lighting created consistent bias patterns. Solved with an aggressive 50% Dropout layer to prevent the model from anchoring on illumination artifacts. |

---

### Data Engineering Pipelines (`scripts_pipeline/`)

| Script | Purpose |
|--------|---------|
| `datasets.py` | Fetches the raw datasets from their mirror (or git history), verifies every file against `datasets/manifests/`, and packages mirror archives. See [`datasets/README.md`](datasets/README.md). |
| `build_dataset.py` | Builds the `blood` vs `non_blood` corpus from six source datasets, removing exact duplicates by SHA-256 and failing loudly on missing folders or LFS pointer files. |
| `prep_ballistics.py` | Pandas-based parser. Translates messy Excel boolean flags (merged headers, normalized newlines) into clean image directories. |
| `split_ballistics.py` | Splits the 273 **original** casings into train / val / test (70/15/15) before any augmentation, grouped by specimen number so the breech-face and firing-pin scans of one casing never straddle a split. Writes `aegis_data/ballistics_split/` plus `manifest.csv`, and `--check` re-verifies an existing split. |
| `expand_ballistics.py` | Offline augmentation (rotation, lighting, zoom, flips), ×10 per image, applied to the **training split only**. Re-runnable; refuses to finish if the leakage check fails. |

---

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/analyze` | Run Keras CNN inference (damage / blood / ballistics / toolmarks) |
| `POST` | `/analyze-face` | Open-set face search across entire `suspect_database/` |
| `POST` | `/verify-suspect` | 1-to-1 FaceNet verification against a named suspect |
| `POST` | `/verify-evidence-integrity` | Re-hash a single evidence file and compare to sealed hash |
| `POST` | `/verify-case-integrity` | Batch re-hash every file in a case |
| `GET`  | `/get-ledger` | Fetch full evidence ledger (all cases) |
| `GET`  | `/list-suspects` | List all images in `suspect_database/` |
| `GET`  | `/get-verifications` | Fetch suspect verification history |
| `GET`  | `/verify-chain` | Walk the hash-chained ledger and report altered, deleted or reordered records |

Upload endpoints also accept optional chain-of-custody fields: `badge`, `gps_lat` + `gps_lng`, and
`client_hash` (the SHA-256 the capture device computed). If `client_hash` doesn't match the bytes the
server received, the upload is rejected with `422` and nothing is recorded.

Uploads must decode fully as JPEG, PNG, WebP or TIFF (max 20 MB by default). Files are stored as
`<sha256>.<ext>` with the extension taken from the decoded format, and an existing evidence file is
never overwritten.

**Static mounts:**
- `GET /uploads/<filename>` — Serve persisted evidence images
- `GET /suspects/<filename>` — Serve suspect database reference images

---

### Cryptographic Integrity System

Integrity is protected at three points:

```
CAPTURE (browser)          SEAL (server)                        VERIFY (on demand)
   │                          │                                     │
   ▼                          ▼                                     ▼
SHA-256 of the file    Re-hash the received bytes,         File check: re-hash the file on disk,
computed on device ──► reject if ≠ device hash        ──►  compare with the ledger      → INTACT / TAMPERED / MISSING
(client_hash)          Append ledger row with                Row check: recompute the row's seal
                       row_hash = SHA-256(prev_hash +        → catches a stored hash edited to match a forged file
                       sealed fields)                       Chain check (/verify-chain): walk every row
                                                             → catches edits, deletions and reordering
```

**Sealed fields:** case number, filename, file URL, officer, badge, timestamp, file SHA-256, device
hash, module, prediction, confidence and GPS. The `integrity` status column is *not* sealed, because it
changes with every check; each check is logged as its own row in `integrity_checks` instead.

**Limit:** rows removed from the *end* of the ledger can't be detected from the database alone. Save
the `head_hash` reported by `/verify-chain` outside the system (case notes, an email, a timestamping
service) and compare against it later.

Databases created before hash-chaining are migrated automatically on startup. Their existing rows are
sealed as they are at that moment, so the chain says nothing about changes made to them earlier.

Three database tables track the full audit trail:

- **`evidence_ledger`** — Every capture event (case, officer, badge, GPS, file, hashes, prediction, integrity status, chain seal)
- **`suspect_verifications`** — Every FaceNet verification run (distance, confidence, verdict)
- **`integrity_checks`** — Every re-hash audit (original vs recomputed hash, flagged boolean)

---

## Frontend — Aegis UI

### Page Architecture

#### `Dashboard.jsx`
System overview with live stats pulled from the ledger. Shows total records, verified count, compromised count, and pending analysis. Entry point for navigating to all other phases.

#### `CapturePage.jsx`
The primary evidence intake interface.
- Officer name and case number input
- AI module selector (damage / blood / ballistics / toolmarks / facial recognition)
- Drag-and-drop image upload zone with electric border animation
- Sends `FormData` to FastAPI and displays real-time results
- On completion, routes to `AnalysisPage` with the evidence payload

#### `AnalysisPage.jsx`
Case-level scene reconstruction. Unlike `CapturePage` which handles single captures, this page aggregates **all evidence for a case** from the ledger.
- Case selector pills — switch between all cases in the ledger
- Expandable evidence cards — each record shows image, prediction, hash, GPS, status
- **"Run Scene Reconstruction" button** — deliberately manual trigger, not automatic
- On trigger: renders dynamic SVG scene visualization (tailored per module type), aggregate confidence bars and case timeline
- **"Run Case Check"** re-hashes every file in the case (`/verify-case-integrity`) and walks the whole ledger chain (`/verify-chain`), then shows how many files match their seal and the ledger head hash to record in the case file

#### `EvidencePage.jsx`
Live view of the hash-chained ledger.
- Filter by status (ALL / VERIFIED / COMPROMISED / PENDING)
- Search by case ID, officer, hash
- Expandable rows with full metadata (case, badge, GPS, file SHA-256, ledger seal, integrity)
- Red tamper alert banner if any compromised records exist
- "Full Analysis" button opens `LedgerRecordModal` with image viewer, file hash, record seal and the sealing steps

#### `VerifyPage.jsx`
Two-tab verification suite:

**Tab 1 — Suspect Verification**
- Upload a probe image (CCTV grab, crime scene photo)
- Select a suspect from the live dropdown (loaded from `/list-suspects`)
- FaceNet computes 128-D embeddings and euclidean distance
- Results: verdict banner (VERIFIED / PROBABLE MATCH / NOT VERIFIED), side-by-side image comparison with face mesh overlay, confidence ring, distance gauge with threshold marker
- All results sealed to ledger automatically

**Tab 2 — Evidence Integrity**
- Single record check: select one evidence ID from dropdown, re-hash, compare
- Batch case check: enter case number, re-hash every file, get full report table
- Hash diff view on TAMPERED records showing original vs recomputed hash
- Live ledger status preview showing integrity state of all records

---

### Component Library

| Component | Description |
|-----------|-------------|
| `HyperspeedBackground` | Canvas-based animated grid with particle streaks. Pure JS, no external dependencies. |
| `TopNav` | Sticky navigation with animated Aegis logo, EQ signal bars, system status indicator, and route-aware active states. |
| `AnimatedUploadZone` | Drag-and-drop zone with electric animated border. Triggers SHA-256 computation on file select. |
| `TiltedEvidenceCard` | 3D mouse-tracking tilt effect via Framer Motion `useSpring` + `rotateX/rotateY` at `perspective: 900px`. |
| `LetterGlitchHash` | Character-by-character hash reveal. Uses `requestAnimationFrame` to cycle random hex chars before settling on the real SHA-256 string. |
| `LedgerSealVisualizer` | Step-by-step view of what sealing does (hash on device → upload hash check → write-once storage → ledger entry → chained seal), filled in with the record's real hash, ledger ID and seal when known. |
| `CrimeSceneMap` | Geographic scene reconstruction widget. Maps evidence GPS coordinates for the active case. |
| `EvidenceTable` | Sortable, filterable evidence table with expandable detail rows. Safe optional chaining on all fields. |
| `PhaseTimeline` | Visual phase-by-phase timeline of the AEGIS workflow. |
| `StatsBar` | 4-cell stats grid with countup animation on mount. |
| `ResultsPanel` | Dynamic AI response injector. Maps backend prediction to the correct UI layout and widgets per module type. |

---

### State & Data Flow

```
User uploads image on CapturePage
        │
        ▼
FormData → POST /analyze or /analyze-face
        │
        ▼
FastAPI returns { prediction, confidence, hash, file_path, case_num }
        │
        ▼
navigate('/analysis', { state: { evidence: result } })
        │
        ▼
AnalysisPage loads → fetchLedger() → GET /get-ledger
        │
        ▼
All records for case_num filtered from ledger
        │
        ▼
Officer clicks "Run Scene Reconstruction"
        │
        ▼
Aggregate confidence, dominant module, timeline built from real data
        │
        ▼
Officer clicks "Seal" (double confirm)
        │
        ▼
8-second lock screen → navigate('/evidence')
```

**`useEvidenceStore.js`** manages ledger state globally. It exposes `log`, `fetchLedger()`, and `isLoading`. Called on mount in both `EvidencePage` and `AnalysisPage` to ensure fresh data.

---

### Design System

#### Typography
| Role | Font | Usage |
|------|------|-------|
| `font-display` | **Syne** | Headings, nav labels, body text |
| `font-mono-cus` | **Space Mono** | All data: hashes, IDs, timestamps, metrics |

#### Color Palette
| Token | Hex | Usage |
|-------|-----|-------|
| Cyber Teal | `#00ffb4` | Primary accent, verified states, interactive elements |
| Ink | `#04080f` | Darkest background |
| Deep Navy | `#080d18` | Card backgrounds |
| Purple | `#a855f7` | Pending states, secondary actions |
| Red Alert | `#ff4d4d` | Compromised/tampered states, warnings |
| Amber | `#f59e0b` | Missing/caution states, body-moved flags |

#### Advanced CSS Techniques
- **Noise grain overlay** — SVG `<feTurbulence>` injected via `body::after` for matte military screen texture
- **Scanline effect** — `repeating-linear-gradient` overlay on all evidence images
- **Glassmorphism** — `backdrop-filter: blur(20px)` on TopNav and modals
- **Corner crosshairs** — CSS absolute-positioned border segments on all image viewers
- **Face mesh SVG** — Procedural SVG overlay with pulsing animated landmarks on facial comparison views

---

## 🔬 Forensic Workflow

```
Phase 01 — CAPTURE
  Officer logs in → enters badge + case number
  Selects AI module → uploads crime scene image
  System computes SHA-256 → sends to FastAPI

Phase 02 — INFERENCE
  EfficientNetB0 classifies image (or FaceNet identifies face)
  Result: prediction label + confidence %
  Record written to ledger.db with hash + metadata

Phase 03 — RECONSTRUCTION (AnalysisPage)
  Officer reviews ALL evidence for the case
  Clicks "Run Scene Reconstruction" to trigger analysis
  Reviews aggregate confidence, timeline, cross-references
  Decides to seal or investigate further

Phase 04 — CASE CHECK
  Officer runs a case check before sign-off
  Every file in the case is re-hashed; the whole ledger chain is walked
  Ledger head hash shown for the officer to record in the case file

Phase 05 — AUDIT (EvidencePage)
  Any officer can view the full hash-chained history
  Tampered records auto-flagged with red alert banner

Phase 06 — VERIFY (VerifyPage)
  Suspect tab: upload probe → FaceNet compares to watchlist
  Integrity tab: re-hash any file → INTACT or TAMPERED verdict
```

---

## Suspect Verification System

AEGIS uses **FaceNet** via the DeepFace library for biometric identification. FaceNet encodes every face into a **128-dimensional embedding vector** capturing geometric relationships — eye spacing, jaw angle, nose bridge distance — rather than raw pixel values.

### How it works

```
Probe image                Reference image
(crime scene / CCTV)       (suspect_database/)
       │                          │
       ▼                          ▼
  FaceNet encoder            FaceNet encoder
       │                          │
       ▼                          ▼
  128-D vector A             128-D vector B
       │                          │
       └──────────────┬───────────┘
                      ▼
             Euclidean L2 distance
                      │
          ┌───────────┴───────────┐
          ▼                       ▼
    distance ≤ 0.40          distance > 0.40
    VERIFIED ✓               NOT VERIFIED ✗
```

### Confidence Mapping

Distance is converted to a human-readable confidence percentage:

```
confidence = max(0, (1 - distance / threshold)) × 100
```

| Distance | Confidence | Verdict |
|----------|-----------|---------|
| 0.00 | 100% | VERIFIED |
| 0.20 | 50% | VERIFIED |
| 0.40 | 0% | NOT VERIFIED (at threshold) |
| > 0.40 | 0% (capped) | NOT VERIFIED |

### Adding Suspects to Watchlist

No retraining. Simply drop a clear face photo into `suspect_database/`:

```bash
cp suspect_photo.jpg suspect_database/First_Last.jpg
```

The filename (without extension) becomes the identity label. The system reads the folder at inference time.

---

## Evidence Integrity Verification

### How SHA-256 sealing works

Every file uploaded through AEGIS is hashed **in memory** before being saved to disk:

```python
file_hash = hashlib.sha256(contents).hexdigest()
```

This hash is stored in `evidence_ledger.sha256_hash` at the moment of capture. The file is then saved to `uploads/` using the first 12 characters of the hash as the filename (`{hash[:12]}.jpg`), ensuring deduplication.

### Re-verification

At any point, an officer can run a verification check:

1. The system reads the original hash from `ledger.db`
2. Re-reads the physical file from `uploads/`
3. Recomputes the SHA-256 from disk
4. Compares the two hashes

```
Original:   a3f8c2d1e9b0...  (sealed at capture)
Recomputed: a3f8c2d1e9b0...  → INTACT   ✓
Recomputed: 7f1a3d9c2b44...  → TAMPERED ✗  (flagged in ledger)
```

If a file has been altered — even a single byte — the hash will be completely different and the record is flagged as `compromised` in the ledger. This is the mathematical guarantee behind SHA-256's avalanche effect.

---

## Academic Defense Notes

### On 100% Accuracy Claims

**Ballistics.** Earlier versions reported 100% validation accuracy from a random 80/20 split taken *after* augmentation. That number was not valid: each original image and its 10 augmented copies were scattered across both sides, and all 600 validation images had a copy of the same source image in training. The pipeline now splits the 273 originals by specimen first (`split_ballistics.py`), augments only the training split, and evaluates once on a held-out test split. Retrained this way, the model scores **39/39 on test (95% CI 91–100%)** and 42/42 on validation.

The score is still 100% because the task is easy, not because the model is good at ballistics: a two-feature baseline (pixel mean and standard deviation) is also perfect on the same test images. Report it as "distinguishes breech-face from firing-pin scans", not as firearm identification. A meaningful ballistics benchmark would need a task such as matching casings fired from the same gun, with splits grouped by firearm.

**Bloodstain.** The deployed model's labels were inverted: it output P(non-blood), while the API reports a score above 0.5 as "Bloodstain Confirmed". On the new held-out test split it was right **0.56%** of the time as served. The model has been retrained (`train_bloodstain.py`) to output P(blood) on a de-duplicated corpus (the malaria download held every image twice; the GI-bleeding images had never been included) with a grouped split. It scores **99.78%** on test (95% CI 99.68–99.85%). That number mostly measures dataset recognition: a baseline that predicts from the source dataset alone scores 99.80%. On GI endoscopy, the only source with both classes, it gets 16/36. Those 36 images come from just two patient exams, so that estimate is very uncertain. Full numbers: `scripts_evaluation/metric_reports/bloodstain_test_metrics.json`.

**Reproducing the ballistics numbers**

```bash
python scripts_pipeline/prep_ballistics.py      # Excel labels -> ballistics_ready/
python scripts_pipeline/split_ballistics.py     # grouped split + leakage check
python scripts_pipeline/expand_ballistics.py    # augment the training split (~25 min on CPU)
python scripts_training/train_ballistics.py     # writes scripts_evaluation/metric_reports/ballistics_test_metrics.json
```

### Evaluation Metrics Used

| Metric | Relevance |
|--------|----------|
| **Precision** | "Trust metric" — what % of positive predictions are correct. A 0.95 Precision on Vehicle Damage means investigators can trust a DAMAGED flag 95% of the time. |
| **Recall** | "Coverage metric" — what % of actual positives are detected. Critical for bloodstain (never miss real evidence). |
| **F1 Score** | Harmonic mean of Precision and Recall. Prevents gaming imbalanced datasets by guessing majority class. |
| **Confusion Matrix** | Per-class breakdown — essential for multi-class modules like Toolmarks. |

Evaluation scripts are in `scripts_evaluation/`. The ballistics test split is listed in `scripts_evaluation/metric_reports/ballistics_split_manifest.csv`, and its results are in `ballistics_test_metrics.json` next to it.

---

## Roadmap

| Feature | Status | Description |
|---------|--------|-------------|
| External anchoring | Planned | Periodically publish the ledger head hash somewhere outside the server (e.g. a public blockchain or timestamping service), so even a full rewrite of the ledger by an administrator is detectable. Today the app is tamper-evident, not tamper-proof. |
| Replicated evidence storage | Planned | Keep evidence files somewhere besides the API server's disk (object storage or IPFS), addressed by their SHA-256. |
| Three.js Crime Scene Viewer | Planned | 3D spatial reconstruction of evidence points using `@react-three/fiber`. Navigate a digital twin of the crime scene. |
| Real-time GPS Mapping | Planned | Live Leaflet.js map with plotted evidence coordinates from EXIF data. |
| PDF Case Report Export | Planned | Auto-generate a court-ready PDF for a full case including all evidence, hashes, officer chain, and AI verdicts. |
| Multi-suspect Watchlist | Partial | Currently supported. UI for bulk watchlist management TBD. |
| Mobile Capture App | Planned | React Native companion app for field evidence capture with automatic GPS tagging. |

---

## License

This project was built for academic research and digital forensics demonstration purposes.

*Property of the AEGIS-Forensics Development Team.*
*Built for advanced digital intelligence and AI validation.*

---

<div align="center">
<sub>AEGIS-FORENSICS v7.0 · React + FastAPI · EfficientNetB0 + FaceNet · SHA-256 Chain of Custody</sub>
</div>
