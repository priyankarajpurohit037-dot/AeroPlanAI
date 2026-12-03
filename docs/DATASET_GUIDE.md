# AeroPlanAI Dataset Architecture & Guide

## 1. Overview & Scope

The AeroPlanAI dataset infrastructure provides a structured repository for multi-hazard computer vision, remote sensing observations, and temporal disaster tracking.

> **Scope Note**: In accordance with project engineering specifications, this infrastructure focuses on dataset schema organization, validation protocols, manifest generation, and inference pipeline compatibility. No model training or fine-tuning is performed in this deployment phase.

---

## 2. Directory Structure

The `datasets/` root is organized into four designated tiers:

```
datasets/
├── raw/                      # Unprocessed source imagery and archive extracts
│   ├── flame_dataset/        # Aerial fire imagery (drones & UAV passes)
│   ├── dfire_dataset/        # High-resolution ground-level fire/smoke imagery
│   ├── floodnet_dataset/     # Post-hurricane urban flood UAV aerial imagery
│   └── custom_disaster/      # Localized multi-hazard test subsets
├── processed/                # Normalized, sanitized, and format-standardized imagery
│   ├── images/               # Standardized JPEG/PNG images (aspect ratio preserved)
│   └── labels/               # YOLO-format bounding box text annotations (.txt)
├── manifests/                # Automated machine-readable JSON index files
│   ├── dataset_manifest.json # Master catalog with dataset-wide class distributions
│   ├── train_manifest.json   # Training subset manifest (70%)
│   ├── val_manifest.json     # Validation subset manifest (15%)
│   └── test_manifest.json    # Hold-out benchmark evaluation subset (15%)
├── documentation/            # Dataset license notices, data collection guidelines, ethics
├── scripts/
│   └── build_manifests.py    # Automated manifest generation and annotation validation tool
└── README.md
```

---

## 3. Supported Classes & Label Schema

AeroPlanAI adopts a normalized 7-class taxonomy for disaster scene understanding:

| Class ID | Class Name | Description | Key Visual Characteristics |
| :--- | :--- | :--- | :--- |
| **0** | `fire` | Active combustion flames, wildfire fronts | High luminance in red/orange channels, thermal gradients |
| **1** | `smoke` | Downwind plumes, smoldering haze, ember clouds | Diffuse gray/white/black envelopes, atmospheric dispersion |
| **2** | `flood` | Water pooling on roadways, river overflow | Specular reflections, dark/brown hue, water line submergence |
| **3** | `road_accident` | Vehicle collisions, overturned vehicles, pileups | Spatial vehicle bounding box IoU overlap > 0.25 |
| **4** | `building_damage`| Structural collapse, partial facade failure | Irregular debris patterns, structural fissures |
| **5** | `person` | Civilians or responders in scene | COCO person class (flagged for safety review only) |
| **6** | `vehicle` | Automobiles, trucks, buses, two-wheelers | COCO vehicle classes used for traffic/accident spatial analysis |

---

## 4. Annotation Format Specification

Annotations adhere strictly to normalized YOLO format coordinates:

```
<class_id> <x_center> <y_center> <width> <height>
```

- `class_id`: Integer between 0 and 6.
- `x_center`: Normalized X coordinate of the bounding box center ($0.0 \le x \le 1.0$).
- `y_center`: Normalized Y coordinate of the bounding box center ($0.0 \le y \le 1.0$).
- `width`: Normalized box width ($0.0 \le w \le 1.0$).
- `height`: Normalized box height ($0.0 \le h \le 1.0$).

### Example Annotation File (`sample_001.txt`)
```text
0 0.4852 0.3214 0.1420 0.2205
1 0.5210 0.2104 0.3540 0.4100
5 0.2105 0.7420 0.0520 0.1200
```

---

## 5. Automated Manifest Generation & Validation

The manifest generation utility scans raw and processed directories, validates normalized coordinate ranges, checks image readability, and produces split manifests.

### Executing the Manifest Generator
```powershell
python datasets/scripts/build_manifests.py
```

### Manifest Output Schema (`dataset_manifest.json`)
```json
{
  "version": "1.0",
  "description": "AeroPlanAI Multi-Hazard Disaster Dataset Index",
  "supported_classes": {
    "0": "fire", "1": "smoke", "2": "flood", "3": "road_accident",
    "4": "building_damage", "5": "person", "6": "vehicle"
  },
  "total_images": 122,
  "total_annotations": 0,
  "class_counts": { "fire": 0, "smoke": 0, ... },
  "splits": {
    "train": [ { "image_path": "...", "width": 640, "height": 480, ... } ],
    "val": [ ... ],
    "test": [ ... ]
  }
}
```

---

## 6. Data Integrity & Ethical Protocols

1. **Privacy Preservation**: Public community submissions undergo path sanitization and strict validation to prevent directory traversal (`re.sub(r"[^a-zA-Z0-9_.-]", "_", ...)`).
2. **Pedestrian Representation**: Detections of visible persons are recorded exclusively for civilian presence and density counting. The system strictly avoids speculating or classifying injury, impairment, or distress based solely on bounding box presence.
3. **Simulated vs. Real Data**: Observational imagery from webcams or uploads is segregated from external synthetic test fixtures to ensure transparent operational provenance.

