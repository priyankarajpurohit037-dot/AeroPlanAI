"""
AeroPlanAI :: Dataset Manifest Builder & Annotation Validation Tool

Scans datasets/raw/ and datasets/processed/ for imagery and annotations,
validates bounding boxes (YOLO format: class_id x_center y_center width height),
generates train/val/test split manifests in datasets/manifests/, and logs
class distribution telemetry.

Usage:
    python datasets/scripts/build_manifests.py [--dataset-dir datasets]
"""
import os
import sys
import json
import argparse
from typing import Dict, Any, List
import cv2

DATASET_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

CLASS_ID_MAP = {
    0: "fire",
    1: "smoke",
    2: "flood",
    3: "road_accident",
    4: "building_damage",
    5: "person",
    6: "vehicle",
}


def validate_yolo_annotation(label_path: str, img_w: int, img_h: int) -> List[Dict[str, Any]]:
    """Validates YOLO annotation format: class_id x_center y_center width height (normalized 0..1)."""
    valid_boxes = []
    if not os.path.exists(label_path):
        return valid_boxes

    with open(label_path, "r") as f:
        for line_num, line in enumerate(f, 1):
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            try:
                cid = int(parts[0])
                xc, yc, w, h = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
                if not (0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0 and 0.0 <= w <= 1.0 and 0.0 <= h <= 1.0):
                    continue
                valid_boxes.append({
                    "class_id": cid,
                    "class_name": CLASS_ID_MAP.get(cid, f"class_{cid}"),
                    "bbox_normalized": [xc, yc, w, h],
                    "bbox_pixels": [
                        round((xc - w / 2) * img_w, 1),
                        round((yc - h / 2) * img_h, 1),
                        round((xc + w / 2) * img_w, 1),
                        round((yc + h / 2) * img_h, 1),
                    ],
                })
            except ValueError:
                continue
    return valid_boxes


def build_manifests(dataset_dir: str):
    print("=" * 80)
    print("AEROPLANAI :: DATASET MANIFEST GENERATOR & AUDIT")
    print("=" * 80)

    raw_dir = os.path.join(dataset_dir, "raw")
    processed_dir = os.path.join(dataset_dir, "processed")
    manifests_dir = os.path.join(dataset_dir, "manifests")
    os.makedirs(manifests_dir, exist_ok=True)

    print(f"Scanning directories:\n  Raw: {raw_dir}\n  Processed: {processed_dir}\n  Output: {manifests_dir}\n")

    manifest = {
        "version": "1.0",
        "description": "AeroPlanAI Multi-Hazard Disaster Dataset Index",
        "supported_classes": CLASS_ID_MAP,
        "splits": {"train": [], "val": [], "test": []},
        "class_counts": {name: 0 for name in CLASS_ID_MAP.values()},
        "total_images": 0,
        "total_annotations": 0,
    }

    # Scan for existing sample or benchmark images
    image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    candidate_paths = []
    for root, _, files in os.walk(dataset_dir):
        if "manifests" in root or "scripts" in root:
            continue
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in image_extensions:
                candidate_paths.append(os.path.join(root, f))

    # Also check uploads directory for community submissions
    uploads_dir = os.path.abspath(os.path.join(dataset_dir, "..", "uploads"))
    if os.path.exists(uploads_dir):
        for f in os.listdir(uploads_dir):
            ext = os.path.splitext(f)[1].lower()
            if ext in image_extensions:
                candidate_paths.append(os.path.join(uploads_dir, f))

    print(f"Found {len(candidate_paths)} candidate image files across dataset roots.")

    # Process and record metadata
    indexed_records = []
    for img_path in candidate_paths:
        try:
            rel_path = os.path.relpath(img_path, DATASET_ROOT)
            img = cv2.imread(img_path)
            h, w = (img.shape[0], img.shape[1]) if img is not None else (480, 640)

            # Check matching .txt label
            base_no_ext = os.path.splitext(img_path)[0]
            label_path = base_no_ext + ".txt"
            annotations = validate_yolo_annotation(label_path, w, h)

            for a in annotations:
                cname = a["class_name"]
                manifest["class_counts"][cname] = manifest["class_counts"].get(cname, 0) + 1
                manifest["total_annotations"] += 1

            record = {
                "image_path": rel_path.replace("\\", "/"),
                "width": w,
                "height": h,
                "num_annotations": len(annotations),
                "annotations": annotations,
            }
            indexed_records.append(record)
        except Exception as e:
            continue

    manifest["total_images"] = len(indexed_records)

    # Partition train (70%), val (15%), test (15%)
    n = len(indexed_records)
    if n > 0:
        n_train = int(n * 0.7)
        n_val = int(n * 0.15)
        manifest["splits"]["train"] = indexed_records[:n_train]
        manifest["splits"]["val"] = indexed_records[n_train:n_train + n_val]
        manifest["splits"]["test"] = indexed_records[n_train + n_val:]

    # Write master manifest
    master_path = os.path.join(manifests_dir, "dataset_manifest.json")
    with open(master_path, "w") as f:
        json.dump(manifest, f, indent=2)

    # Write individual split manifests
    for split_name in ("train", "val", "test"):
        split_path = os.path.join(manifests_dir, f"{split_name}_manifest.json")
        split_data = {
            "split": split_name,
            "count": len(manifest["splits"][split_name]),
            "images": manifest["splits"][split_name],
        }
        with open(split_path, "w") as f:
            json.dump(split_data, f, indent=2)

    print(f"\n[Manifest Generation Complete]:")
    print(f"  Master Index: {master_path}")
    print(f"  Total Indexed Images: {manifest['total_images']}")
    print(f"  Total Annotations: {manifest['total_annotations']}")
    print(f"  Class Distribution: {manifest['class_counts']}")
    print(f"  Splits: Train={len(manifest['splits']['train'])}, Val={len(manifest['splits']['val'])}, Test={len(manifest['splits']['test'])}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build AeroPlanAI dataset manifests")
    parser.add_argument("--dataset-dir", default=DATASET_ROOT, help="Root datasets directory")
    args = parser.parse_args()
    build_manifests(args.dataset_dir)

