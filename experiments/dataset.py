from pathlib import Path

import numpy as np
import pandas as pd

from backend.topology import SERVICES

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["cpu", "memory", "latency", "error_rate", "requests"]
SCENARIOS = [
    ("cpu_overload", "api", [24, 1, 56, .012, 5]),
    ("memory_leak", "redis", [3, 27, 45, .008, 0]),
    ("db_delay", "postgres", [2, 1, 145, .015, -8]),
    ("api_errors", "api", [2, 2, 36, .072, -10]),
    ("traffic_spike", "frontend", [18, 4, 86, .015, 105]),
    ("compound", "ai", [22, 16, 97, .043, 21]),
    ("normal_growth", "frontend", [11, 3, 21, .002, 90]),
    ("gradual", "llm", [10, 13, 70, .009, -5]),
]


def generate(seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    length = 780
    for split_index, split in enumerate(("train", "validation", "test")):
        minutes = np.arange(length) + length * split_index
        for service_index, service in enumerate(SERVICES):
            demand = np.sin(minutes / 44 + service_index / 5) + .5 * np.sin(minutes / 17)
            offsets = np.array([service_index * 2, service_index * 3, service_index * 9, 0, -service_index * 8])
            values = (
                np.array([41, 55, 115, .012, 220]) + offsets
                + demand[:, None] * np.array([9, 4, 22, .004, 49])
                + rng.normal(size=(length, 5)) * np.array([7, 5, 21, .007, 21])
            )
            labels = np.full(length, "normal", dtype="<U24")
            for index, (scenario, source, shift) in enumerate(SCENARIOS):
                if service != source or (split == "train" and scenario != "normal_growth"):
                    continue
                start = 35 + index * 91 + rng.integers(0, 15)
                duration = 30 if index != 7 else 80
                ramp = np.linspace(.25, 1.25, duration) if scenario in {"memory_leak", "gradual", "normal_growth"} else 1
                strength = np.broadcast_to(ramp, (duration,)) * rng.uniform(.65, 1.3, duration)
                values[start:start + duration] += strength[:, None] * shift
                labels[start:start + duration] = scenario
            values = np.clip(values, [0, 0, 1, 0, 0], [100, 100, np.inf, 1, np.inf])
            values[:, 4] = np.rint(values[:, 4])
            frame = pd.DataFrame(values, columns=FEATURES)
            frame["timestamp"] = pd.Timestamp("2025-01-01", tz="UTC") + pd.to_timedelta(minutes, unit="min")
            frame["service"] = service
            frame["split"] = split
            frame["scenario"] = labels
            frame["anomaly"] = ~frame.scenario.isin(["normal", "normal_growth"])
            frames.append(frame)
    return pd.concat(frames, ignore_index=True).sort_values(["timestamp", "service"]).reset_index(drop=True)


if __name__ == "__main__":
    destination = ROOT / "data" / "metrics.csv"
    destination.parent.mkdir(exist_ok=True)
    generate().to_csv(destination, index=False)
