import json
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler
from sklearn.svm import OneClassSVM
from torch import nn

from experiments.dataset import FEATURES, ROOT, generate

WINDOW = 12


class Statistical:
    def __init__(self, method):
        self.method = method

    def fit(self, values):
        if self.method == "Z-score":
            self.center, self.scale = values.mean(0), values.std(0)
        else:
            lower, self.center, upper = np.quantile(values, [.25, .5, .75], axis=0)
            self.scale = upper - lower
        return self

    def score(self, values):
        if self.method == "Threshold":
            return (values / np.array([85, 88, 250, .06, 390])).max(1)
        return (np.abs(values - self.center) / np.maximum(self.scale, 1e-8)).max(1)


class Reconstructor(nn.Module):
    def __init__(self, recurrent=False):
        super().__init__()
        self.recurrent = recurrent
        count = len(FEATURES)
        if recurrent:
            self.encoder = nn.LSTM(count, 12, batch_first=True)
            self.decoder = nn.LSTM(12, 12, batch_first=True)
            self.output = nn.Linear(12, count)
        else:
            self.encoder = nn.Sequential(nn.Linear(count, 16), nn.ReLU(), nn.Linear(16, 3))
            self.decoder = nn.Sequential(nn.Linear(3, 16), nn.ReLU(), nn.Linear(16, count))

    def forward(self, values):
        if self.recurrent:
            _, (hidden, _) = self.encoder(values)
            decoded, _ = self.decoder(hidden[-1, :, None, :].expand(-1, values.size(1), -1))
            return self.output(decoded)
        return self.decoder(self.encoder(values))


def inputs(frame, scaler, recurrent):
    if not recurrent:
        return scaler.transform(frame[FEATURES].to_numpy()), frame
    windows, ends = [], []
    for _, group in frame.groupby("service"):
        values = scaler.transform(group[FEATURES].to_numpy())
        windows.extend(values[end - WINDOW + 1:end + 1] for end in range(WINDOW - 1, len(group)))
        ends.extend(group.index[WINDOW - 1:])
    return np.asarray(windows), frame.loc[ends]


def score(model, values):
    if isinstance(model, Reconstructor):
        with torch.inference_mode():
            tensor = torch.as_tensor(values, dtype=torch.float32)
            loss = (model(tensor) - tensor).square()
            return loss.flatten(1).mean(1).numpy()
    if isinstance(model, Statistical):
        return model.score(values)
    return -model.decision_function(values)


def fit_neural(model, train, validation):
    torch.manual_seed(42)
    optimizer = torch.optim.Adam(model.parameters(), lr=.003)
    tensor = torch.as_tensor(train, dtype=torch.float32)
    losses, best, best_loss, stale = [], None, float("inf"), 0
    for epoch in range(30):
        batch_losses = []
        for indices in torch.randperm(len(tensor)).split(128):
            batch = tensor[indices]
            loss = (model(batch) - batch).square().mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            batch_losses.append(loss.item())
        val_loss = float(score(model, validation).mean())
        losses.append({"epoch": epoch + 1, "train": float(np.mean(batch_losses)), "validation": val_loss})
        if val_loss < best_loss - 1e-5:
            best_loss, stale = val_loss, 0
            best = {key: value.clone() for key, value in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 4:
                break
    model.load_state_dict(best)
    return losses


def evaluate():
    torch.set_num_threads(2)
    torch.manual_seed(42)
    data = generate()
    train, valid, test = (data[data.split == split] for split in ("train", "validation", "test"))
    candidates = [
        (method, Statistical(method), None) for method in ("Threshold", "Z-score", "IQR")
    ] + [
        ("Isolation Forest", IsolationForest(n_estimators=100, random_state=42), StandardScaler()),
        ("LOF", LocalOutlierFactor(novelty=True, n_neighbors=30), RobustScaler()),
        ("One-Class SVM", OneClassSVM(nu=.03), StandardScaler()),
        ("One-Class SVM", OneClassSVM(nu=.03), MinMaxScaler()),
        ("Autoencoder", Reconstructor(), StandardScaler()),
        ("LSTM Autoencoder", Reconstructor(True), StandardScaler()),
    ]
    prepared = []
    for name, model, scaler in candidates:
        started = perf_counter()
        recurrent = isinstance(model, Reconstructor) and model.recurrent
        if scaler is None:
            x_train, x_val, val_rows = train[FEATURES].to_numpy(), valid[FEATURES].to_numpy(), valid
        else:
            scaler.fit(train[FEATURES].to_numpy())
            x_train, _ = inputs(train, scaler, recurrent)
            x_val, val_rows = inputs(valid, scaler, recurrent)
        if isinstance(model, Reconstructor):
            losses = fit_neural(model, x_train, x_val[~val_rows.anomaly.to_numpy()])
        else:
            model.fit(x_train)
            losses = []
        training_ms = (perf_counter() - started) * 1000
        val_scores = score(model, x_val)
        thresholds = [1.] if name == "Threshold" else np.unique(np.quantile(val_scores, np.linspace(.8, 1, 101)))
        best_f1, threshold = max(
            (f1_score(val_rows.anomaly, val_scores >= threshold, zero_division=0), float(threshold))
            for threshold in thresholds
        )
        prepared.append((best_f1, name, model, scaler, recurrent, threshold, training_ms, losses))

    selected = max(prepared, key=lambda row: (row[0], -row[6]))
    output = []
    for candidate in prepared:
        val_f1, name, model, scaler, recurrent, threshold, training_ms, losses = candidate
        started = perf_counter()
        values, rows = (test[FEATURES].to_numpy(), test) if scaler is None else inputs(test, scaler, recurrent)
        scores = score(model, values)
        inference_ms = (perf_counter() - started) * 1000
        predicted = scores >= threshold
        actual = rows.anomaly.to_numpy()
        result = {
            "model": name, "scaler": type(scaler).__name__ if scaler else "none",
            "selected": candidate is selected, "threshold": threshold, "validation_f1": val_f1,
            "precision": precision_score(actual, predicted, zero_division=0),
            "recall": recall_score(actual, predicted, zero_division=0),
            "f1": f1_score(actual, predicted, zero_division=0),
            "average_precision": average_precision_score(actual, scores),
            "pr_auc": float(np.trapezoid(*_pr_curve(actual, scores))),
            "false_positive_rate": float(predicted[~actual].mean()),
            "training_ms": training_ms, "inference_ms": inference_ms, "rows": len(rows),
            "scenarios": {
                label: {"rows": int(mask.sum()), "alert_rate": float(predicted[mask].mean())}
                for label in sorted(rows.scenario.unique()) if (mask := rows.scenario.to_numpy() == label).any()
            },
            "loss": losses,
            "score_summary": {label: np.quantile(scores[mask], [.1, .5, .9]).tolist()
                              for label, mask in [("normal", ~actual), ("anomaly", actual)]},
        }
        output.append(result)
        if candidate is selected:
            (ROOT / "models").mkdir(exist_ok=True)
            artifact = {"model": model if not losses else None, "scaler": scaler, "name": name,
                        "threshold": threshold, "recurrent": recurrent, "neural": bool(losses)}
            if losses:
                torch.save(model.state_dict(), ROOT / "models/selected.pt")
            joblib.dump(artifact, ROOT / "models/selected.joblib")
    directory = ROOT / "docs/experiment-results"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "models.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    pd.DataFrame(output).drop(columns=["scenarios", "loss", "score_summary"]).to_csv(directory / "models.csv", index=False)
    return output


def _pr_curve(actual, scores):
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(actual, scores)
    return precision[::-1], recall[::-1]


if __name__ == "__main__":
    from experiments.train import evaluate as run_evaluation

    run_evaluation()
