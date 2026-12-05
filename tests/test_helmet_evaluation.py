from datetime import datetime
import sqlite3
import pytest

from scripts.evaluate_traffic import match_events
from scripts.split_dataset_by_video import split_dataset_by_sequence
from src.database.db_manager import DatabaseManager
from src.pipeline import event_clock
from src.rules.helmet_rule import HelmetInfractionRule


MOTO = {"track_id": 1, "curr_bbox": [0, 40, 100, 100]}
RIDERS = [{"bbox": [5, 25, 45, 95]}, {"bbox": [55, 25, 95, 95]}]
HELMET = {"bbox": [10, 27, 30, 43], "class_name": "helmet", "confidence": 0.9}
NO_HELMET = {"bbox": [60, 27, 80, 43], "class_name": "no_helmet", "confidence": 0.9}


def test_missing_model_and_missing_head_are_indeterminate():
    rule = HelmetInfractionRule(min_confirm_frames=1)
    assert not rule.evaluate_frame([MOTO], RIDERS, [HELMET, NO_HELMET])
    assert rule.decisions == {1: "indeterminado"}
    rule.set_model_availability(True)
    assert not rule.evaluate_frame([MOTO], RIDERS, [HELMET])
    assert rule.decisions == {1: "indeterminado"}


def test_two_riders_and_deduplication():
    rule = HelmetInfractionRule(model_available=True, min_confirm_frames=2)
    assert not rule.evaluate_frame([MOTO], RIDERS, [HELMET, NO_HELMET])
    alerts = rule.evaluate_frame([MOTO], RIDERS, [HELMET, NO_HELMET])
    assert len(alerts) == 1
    assert rule.decisions == {1: "sin_casco"}
    assert not rule.evaluate_frame([MOTO], RIDERS, [HELMET, NO_HELMET])


def test_migrates_previous_counts_and_persists_decisions(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE conteos_vehiculares (
                conteo_id INTEGER PRIMARY KEY, sesion_id INTEGER, fecha TEXT, hora TEXT,
                hora_franja TEXT, camara TEXT, track_id INTEGER, tipo_vehiculo TEXT,
                sentido TEXT, confianza REAL
            )
        """)
        conn.execute("INSERT INTO conteos_vehiculares (hora_franja, tipo_vehiculo) VALUES ('09:00', 'car')")
    db = DatabaseManager(path)
    assert list(db.get_hourly_counts()["hora_franja"]) == ["09:00"]
    session = db.start_session("demo")
    assert db.get_helmet_kpis(session) == {}
    db.save_helmet_decisions(session, {1: "indeterminado"})
    assert db.get_helmet_kpis(session) == {"indeterminado": 1}
    db.save_helmet_decisions(session, {1: "con_casco"})
    db.save_helmet_decisions(session, {1: "sin_casco", 2: "con_casco"})
    assert db.get_helmet_kpis(session) == {"sin_casco": 1, "con_casco": 1}
    db.insert_conteo({"sesion_id": session, "track_id": 2, **event_clock(63.5, None)})
    assert list(db.get_hourly_counts(session, elapsed=True)["hora_franja"]) == [1]
    assert db.get_hourly_counts(session).empty


def test_video_capture_clock_crosses_midnight():
    clock = event_clock(63.5, datetime.fromisoformat("2025-07-01T23:59:00-05:00"))
    assert clock == {"video_segundos": 63.5, "fecha": "2025-07-02", "hora": "00:00:03", "hora_franja": "00:00"}


def test_event_matching_penalizes_duplicate_alerts():
    box = [0, 0, 100, 100]
    alert = {"video_segundos": 2.1, "moto_bbox": box}
    refs = [{"samples": [{"seconds": 2, "bbox": box}]}]
    fp, fn = match_events([alert, alert], refs, tolerance=0.5)
    assert fp == [alert]
    assert fn == []


def test_manifest_rejects_splits_with_shared_recordings(tmp_path):
    images, labels, output = (tmp_path / folder for folder in ("images", "labels", "out"))
    images.mkdir()
    labels.mkdir()
    for name in ("a", "b", "c"):
        (images / f"{name}.jpg").touch()
        (labels / f"{name}.txt").touch()
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "image,session,origin,permission,split\n"
        "a.jpg,recording,public,license,train\n"
        "b.jpg,recording,public,license,val\n"
        "c.jpg,other,local,permission,test\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="más de un subconjunto"):
        split_dataset_by_sequence(images, labels, output, manifest=manifest)
    assert not output.exists()
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("b.jpg,recording", "b.jpg,validation"),
        encoding="utf-8",
    )
    split_dataset_by_sequence(images, labels, output, manifest=manifest)
    assert (output / "images/test/c.jpg").is_file()
