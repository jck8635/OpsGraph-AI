import json
import os
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

from experiments.dataset import FEATURES, ROOT, generate


@lru_cache(maxsize=1)
def metrics():
    path = ROOT / "data/metrics.csv"
    frame = pd.read_csv(path) if path.exists() else generate()
    return frame[frame.split == "test"].copy()


@lru_cache(maxsize=1)
def detector():
    path = ROOT / "models/selected.joblib"
    if not path.exists():
        return None
    artifact = joblib.load(path)
    if artifact["neural"]:
        import torch

        from experiments.train import Reconstructor

        model = Reconstructor(artifact["recurrent"])
        model.load_state_dict(torch.load(ROOT / "models/selected.pt", map_location="cpu", weights_only=True))
        artifact["model"] = model.eval()
    return artifact


def readings(service, count):
    frame = metrics()
    rows = frame[frame.service == service].tail(max(count + 11, 12))
    artifact = detector()
    if artifact:
        scaler = artifact["scaler"]
        model = artifact["model"]
        if artifact["neural"]:
            from experiments.train import inputs, score

            values, rows = inputs(rows, scaler, artifact["recurrent"])
            scores = score(model, values)
        elif scaler:
            scores = -model.decision_function(scaler.transform(rows[FEATURES].to_numpy()))
        else:
            scores = model.score(rows[FEATURES].to_numpy())
        name, threshold = artifact["name"], artifact["threshold"]
    else:
        scores = (rows[FEATURES].to_numpy() / [85, 88, 250, .06, 390]).max(1)
        name, threshold = "Threshold (fixed fallback)", 1.
    rows = rows.assign(score=scores, alert=scores >= threshold)
    return {"model": name, "threshold": threshold,
            "rows": rows[["timestamp", *FEATURES, "score", "alert"]].tail(count).to_dict("records")}


def history(report=None):
    path = ROOT / Path(os.getenv("OPSGRAPH_HISTORY_PATH", "data/incidents.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        if report is not None:
            database.execute("INSERT INTO reports(payload) VALUES (?)", (json.dumps(report, ensure_ascii=False),))
        return [{"id": key, **json.loads(payload)}
                for key, payload in database.execute("SELECT id,payload FROM reports ORDER BY id DESC LIMIT 50")]
