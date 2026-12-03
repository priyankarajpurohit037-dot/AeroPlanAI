"""
AeroPlanAI :: YOLOv11 Disaster & Person Fine-Tuning Pipeline

Trains or fine-tunes a custom YOLOv11 model (default base: yolo11m.pt) on a
YOLO-format dataset under `datasets/processed/` (matching the 7-class schema
in `datasets/scripts/build_manifests.py`) and exports `best.pt` to
`backend/ml/weights/yolo11_disaster.pt`.

Usage:
    python datasets/scripts/train_yolo11_disaster.py --epochs 50 --imgsz 640
"""
import argparse
import os
import shutil
import sys


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_ROOT = os.path.join(REPO_ROOT, "datasets", "processed")
DEFAULT_YAML_PATH = os.path.join(REPO_ROOT, "datasets", "disaster.yaml")
DEFAULT_EXPORT_PATH = os.path.join(REPO_ROOT, "backend", "ml", "weights", "yolo11_disaster.pt")

CLASS_NAMES = {
    0: "fire",
    1: "smoke",
    2: "flood",
    3: "road_accident",
    4: "building_damage",
    5: "person",
    6: "vehicle",
}


def write_dataset_yaml(data_root: str, yaml_path: str) -> str:
    """Writes an Ultralytics-compatible dataset YAML pointing at train/val splits."""
    train_rel = "images/train" if os.path.isdir(os.path.join(data_root, "images", "train")) else "images"
    val_rel = "images/val" if os.path.isdir(os.path.join(data_root, "images", "val")) else train_rel
    names_block = "\n".join(f"  {cid}: {name}" for cid, name in CLASS_NAMES.items())
    content = (
        f"path: {os.path.abspath(data_root).replace(os.sep, '/')}\n"
        f"train: {train_rel}\n"
        f"val: {val_rel}\n"
        f"names:\n{names_block}\n"
    )
    os.makedirs(os.path.dirname(yaml_path), exist_ok=True)
    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write(content)
    return yaml_path


def count_labeled_images(data_root: str) -> tuple[int, int]:
    """Counts image and YOLO label files under `datasets/processed`."""
    img_dir = os.path.join(data_root, "images")
    lbl_dir = os.path.join(data_root, "labels")
    img_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    n_imgs = 0
    n_lbls = 0
    if os.path.isdir(img_dir):
        for root, _, files in os.walk(img_dir):
            n_imgs += sum(1 for f in files if os.path.splitext(f)[1].lower() in img_exts)
    if os.path.isdir(lbl_dir):
        for root, _, files in os.walk(lbl_dir):
            n_lbls += sum(1 for f in files if f.lower().endswith(".txt"))
    return n_imgs, n_lbls


def main():
    parser = argparse.ArgumentParser(description="Fine-tune YOLOv11 on AeroPlanAI disaster classes.")
    parser.add_argument("--data-root", default=DEFAULT_DATA_ROOT)
    parser.add_argument("--base-weights", default="yolo11m.pt")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--export-path", default=DEFAULT_EXPORT_PATH)
    args = parser.parse_args()

    n_imgs, n_lbls = count_labeled_images(args.data_root)
    if n_imgs == 0 or n_lbls == 0:
        print(
            f"[AeroPlanAI] No labeled dataset found under {args.data_root} "
            f"(images={n_imgs}, labels={n_lbls}).\n"
            "Populate datasets/processed/images/{train,val} and labels/{train,val}, then re-run.\n"
            "Until fine-tuned weights exist, runtime uses high-accuracy calibrated yolo11m.pt.",
            file=sys.stderr,
        )
        sys.exit(2)

    os.environ.setdefault("YOLO_CONFIG_DIR", os.path.join(REPO_ROOT, "cache"))
    from ultralytics import YOLO

    yaml_path = write_dataset_yaml(args.data_root, DEFAULT_YAML_PATH)
    model = YOLO(args.base_weights)
    results = model.train(
        data=yaml_path,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        patience=15,
        cos_lr=True,
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.4,
        fliplr=0.5,
        project=os.path.join(REPO_ROOT, "runs", "train"),
        name="aeroplan_disaster_v1",
        exist_ok=True,
    )

    best_pt = os.path.join(str(results.save_dir), "weights", "best.pt")
    if os.path.exists(best_pt):
        os.makedirs(os.path.dirname(args.export_path), exist_ok=True)
        shutil.copy2(best_pt, args.export_path)
        print(f"Exported best checkpoint -> {args.export_path}")


if __name__ == "__main__":
    main()
