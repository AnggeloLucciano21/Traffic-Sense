"""
Script para partición de dataset en train (70%), val (20%) y test (10%).
Agrupa por prefijo de secuencia o video para prevenir la fuga de información (data leakage),
asegurando que fotogramas contiguos pertenezcan al mismo subconjunto.
"""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
import random
import shutil
from typing import Dict, List


def split_dataset_by_sequence(
    images_dir: str | Path,
    labels_dir: str | Path,
    output_dir: str | Path = "data/processed",
    train_ratio: float = 0.70,
    val_ratio: float = 0.20,
    seed: int = 42,
    manifest: str | Path | None = None,
) -> None:
    img_path = Path(images_dir)
    lbl_path = Path(labels_dir)
    out_path = Path(output_dir)

    # Buscar todas las imágenes válidas
    extensions = ("*.jpg", "*.jpeg", "*.png")
    image_files = []
    for ext in extensions:
        image_files.extend(list(img_path.glob(ext)))

    if not image_files:
        raise ValueError(f"No se encontraron imágenes en {img_path}")

    # Agrupar por prefijo (ej. 'seq01_frame0045.jpg' -> 'seq01')
    groups: Dict[str, List[Path]] = defaultdict(list)
    for img in image_files:
        prefix = img.stem.split("_frame")[0] if "_frame" in img.stem else img.stem.split("_")[0]
        groups[prefix].append(img)

    group_keys = sorted(groups)
    random.Random(seed).shuffle(group_keys)

    n_groups = len(group_keys)
    n_train = max(1, int(n_groups * train_ratio))
    n_train = min(n_train, n_groups - 2)
    n_val = min(max(1, int(n_groups * val_ratio)), n_groups - n_train - 1)

    train_groups = set(group_keys[:n_train])
    val_groups = set(group_keys[n_train:n_train + n_val])
    assignments = {
        img.name: "train" if group in train_groups else "val" if group in val_groups else "test"
        for group, images in groups.items() for img in images
    }
    manifest_rows = []
    if manifest:
        with Path(manifest).open(encoding="utf-8-sig", newline="") as stream:
            manifest_rows = list(csv.DictReader(stream))
        assignments = {}
        sessions = {}
        for row in manifest_rows:
            name, session, split = (row[key].strip() for key in ("image", "session", "split"))
            if (not name or not session or name in assignments or split not in ("train", "val", "test")
                    or row["origin"].strip() not in ("public", "local") or not row["permission"].strip()):
                raise ValueError(f"Fila de manifiesto inválida: {row}")
            if sessions.setdefault(session, split) != split:
                raise ValueError(f"La sesión {session} aparece en más de un subconjunto")
            assignments[name] = split
        if assignments.keys() != {image.name for image in image_files}:
            raise ValueError("El manifiesto debe corresponder exactamente a las imágenes de entrada")
    elif n_groups < 3:
        raise ValueError("Se necesitan al menos tres sesiones para separar train, val y test")

    if set(assignments.values()) != {"train", "val", "test"}:
        raise ValueError("Cada subconjunto debe contener imágenes")
    if len({image.stem for image in image_files}) != len(image_files):
        raise ValueError("Hay imágenes que compartirían un mismo nombre de etiqueta")
    for image in image_files:
        if not (lbl_path / f"{image.stem}.txt").is_file():
            raise ValueError(f"Falta una etiqueta para {image.name}; usa un .txt vacío para fondo verificado")
    if any((out_path / kind / split).is_dir() and any((out_path / kind / split).iterdir())
           for kind in ("images", "labels") for split in ("train", "val", "test")):
        raise ValueError("Usa un directorio de salida nuevo para evitar residuos de particiones anteriores")

    # Preparar directorios de destino
    for split in ("train", "val", "test"):
        (out_path / "images" / split).mkdir(parents=True, exist_ok=True)
        (out_path / "labels" / split).mkdir(parents=True, exist_ok=True)

    counts = {"train": 0, "val": 0, "test": 0}

    for img in image_files:
        split_name = assignments[img.name]
        shutil.copy2(img, out_path / "images" / split_name / img.name)
        shutil.copy2(lbl_path / f"{img.stem}.txt", out_path / "labels" / split_name / f"{img.stem}.txt")
        counts[split_name] += 1
    if manifest:
        shutil.copy2(manifest, out_path / "manifest.csv")

    total = sum(counts.values())
    print("[OK] Partición completada por sesión" if manifest else "[OK] Partición por prefijo; verifica las sesiones de origen")
    print(f"    - Train: {counts['train']} imágenes ({counts['train']/total*100:.1f}%)")
    print(f"    - Val:   {counts['val']} imágenes ({counts['val']/total*100:.1f}%)")
    print(f"    - Test:  {counts['test']} imágenes ({counts['test']/total*100:.1f}%)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Partición agrupada por video para evitar Data Leakage")
    parser.add_argument("--images-dir", type=str, default="data/datasets/raw_images")
    parser.add_argument("--labels-dir", type=str, default="data/processed/labels")
    parser.add_argument("--output-dir", type=str, default="data/processed")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    split_dataset_by_sequence(args.images_dir, args.labels_dir, args.output_dir, seed=args.seed, manifest=args.manifest)
