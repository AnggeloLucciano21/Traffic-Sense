"""Evalúa variantes del pipeline sobre clips locales anotados."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import platform
from statistics import mean
from time import perf_counter

from src.config_loader import load_config
from src.pipeline import TrafficSensePipeline
from src.rules.geometry import compute_iou


def match_events(alerts, references, tolerance):
    """Cada referencia puede explicar como máximo una alerta."""
    unmatched = set(range(len(references)))
    false_positives = []
    for alert in alerts:
        candidates = [
            (compute_iou(alert["moto_bbox"], sample["bbox"]), index)
            for index in sorted(unmatched)
            for sample in references[index]["samples"]
            if abs(alert["video_segundos"] - sample["seconds"]) <= tolerance
        ]
        overlap, index = max(candidates, default=(0, -1))
        if overlap >= 0.5:
            unmatched.remove(index)
        else:
            false_positives.append(alert)
    return false_positives, [references[index] for index in sorted(unmatched)]


def evaluate(config, clips, weight, tolerance, single_frame=False):
    config = deepcopy(config)
    config["database"]["auto_create_schema"] = False
    config["helmet"]["model_path"] = str(weight)
    if single_frame:
        config["helmet"].update(window_size_frames=1, min_confirm_frames=1)
    pipeline = TrafficSensePipeline(config=config)
    if not pipeline.detector.has_helmet_model:
        raise ValueError(f"No se pudo cargar un modelo válido de casco: {weight}")
    reports = []
    frames = 0
    start = perf_counter()
    for clip in clips:
        alerts = []
        stats = None
        for _, stats in pipeline.process_stream(clip["video"], save_db=False):
            frames += 1
            alerts.extend(stats["nuevas_alertas"])
        if stats is None:
            raise ValueError(f"Video sin fotogramas: {clip['video']}")
        fp, fn = match_events(alerts, clip["no_helmet"], tolerance)
        reports.append({
            "video": clip["video"],
            "tp": len(alerts) - len(fp), "fp": len(fp), "fn": len(fn),
            "false_positives": fp, "missed_events": fn,
            "manual_count": clip["manual_count"], "predicted_count": stats["total_vehiculos"],
            "indeterminate": stats["casco_indeterminados"],
        })
    fps = frames / (perf_counter() - start)
    tp, fp, fn = (sum(report[key] for report in reports) for key in ("tp", "fp", "fn"))
    manual_total = sum(report["manual_count"] for report in reports)
    errors = [abs(report["predicted_count"] - report["manual_count"]) for report in reports]
    return {
        "weights": str(weight), "clips": len(reports), "frames": frames, "fps": fps,
        "tp": tp, "fp": fp, "fn": fn, "reference_events": tp + fn,
        "indeterminate": sum(report["indeterminate"] for report in reports),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "count_mae": mean(errors), "count_relative_error": sum(errors) / manual_total if manual_total else None,
        "per_clip": reports,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--public-weights", type=Path, required=True)
    parser.add_argument("--mixed-weights", type=Path, required=True)
    parser.add_argument("--config")
    parser.add_argument("--tolerance", type=float, default=0.5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    clips = json.loads(args.clips.read_text(encoding="utf-8"))
    if not clips or args.tolerance < 0:
        parser.error("Se necesitan clips anotados y una tolerancia no negativa.")
    config = load_config(args.config)
    report = {
        "device": config["project"]["target_device"],
        "platform": platform.platform(),
        "processor": platform.processor(),
        "resolution": [config["video"]["resize_width"], config["video"]["resize_height"]],
        "tolerance_seconds": args.tolerance,
        "temporal_rule": {key: config["helmet"][key] for key in ("window_size_frames", "min_confirm_frames")},
        "public_temporal": evaluate(config, clips, args.public_weights, args.tolerance),
        "mixed_temporal": evaluate(config, clips, args.mixed_weights, args.tolerance),
        "mixed_single_frame": evaluate(config, clips, args.mixed_weights, args.tolerance, single_frame=True),
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
