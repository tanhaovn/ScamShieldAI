"""Metrics and voluntary human ratings with explicit provenance and denominators."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json

from backend.app.db.models import ExplanationRating


LABELS = ("an_toan", "nghi_ngo", "nguy_hiem")


def explanation_summary(db):
    rows = db.query(ExplanationRating).all()
    count = len(rows)
    mean = sum(row.usefulness for row in rows) / count if count else None
    return {
        "count": count,
        "participants": len({row.user_id for row in rows}),
        "scans": len({row.scan_id for row in rows}),
        "mean_usefulness_1_to_5": round(mean, 3) if mean is not None else None,
        "normalized_mean": round((mean - 1) / 4, 4) if mean is not None else None,
        "normalization": "(mean_usefulness_1_to_5 - 1) / 4",
        "distribution": {str(value): sum(row.usefulness == value for row in rows) for value in range(1, 6)},
        "scope": "Voluntary ratings across scans/versions; not a controlled human study.",
    }


def prediction_metrics(cases, label_scheme="three_class"):
    labels = LABELS if label_scheme == "three_class" else ("an_toan", "alert")
    def label(value):
        return value if label_scheme == "three_class" else ("an_toan" if value == "an_toan" else "alert")
    matrix = {actual: {predicted: 0 for predicted in labels} for actual in labels}
    for row in cases:
        matrix[label(row["expected"])][label(row["predicted"])] += 1
    def divide(n, d):
        return round(n / d, 4) if d else None
    per_class = {}
    f1_values = []
    for key in labels:
        tp = matrix[key][key]
        fp = sum(matrix[other][key] for other in labels if other != key)
        fn = sum(matrix[key][other] for other in labels if other != key)
        f1_values.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0)
        per_class[key] = {"precision": divide(tp, tp + fp), "recall": divide(tp, tp + fn), "f1": divide(2 * tp, 2 * tp + fp + fn), "support": sum(matrix[key].values())}
    tn = matrix["an_toan"]["an_toan"]
    fp = sum(matrix["an_toan"][key] for key in labels if key != "an_toan")
    fn = sum(matrix[key]["an_toan"] for key in labels if key != "an_toan")
    tp = len(cases) - tn - fp - fn
    supported = all(item["support"] for item in per_class.values())
    return {
        "samples": len(cases), "labels": list(labels), "label_scheme": label_scheme,
        "confusion_matrix": matrix, "per_class": per_class,
        "macro_f1": round(sum(f1_values) / len(labels), 4) if supported else None,
        "macro_f1_scope": "All declared classes require ground-truth support; otherwise Macro-F1 is undefined.",
        "accuracy": divide(sum(matrix[key][key] for key in labels), len(cases)),
        "binary": {"true_positive": tp, "true_negative": tn, "false_positive": fp, "false_negative": fn, "recall": divide(tp, tp + fn), "false_alarm_rate": divide(fp, fp + tn)},
    }


def build_research_report(payload):
    cases = [row.model_dump() for row in payload.cases]
    ordered = sorted(cases, key=lambda row: row["id"])
    canonical = json.dumps([{key: value for key, value in row.items() if key != "predicted"} for row in ordered], sort_keys=True, ensure_ascii=False).encode("utf-8")
    return {
        "dataset_name": payload.dataset_name, "source": payload.source,
        "detector_version": payload.detector_version,
        "provenance": payload.provenance, "independence_verified": False,
        "scope": "Metrics apply only to submitted predictions. Declared holdout provenance is not independently verified; not a field-accuracy claim.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_sha256": hashlib.sha256(canonical).hexdigest(),
        "prediction_sha256": hashlib.sha256(json.dumps(ordered, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
        "sample_fingerprint": hashlib.sha256("\n".join(sorted(row["sample_sha256"] for row in cases)).encode()).hexdigest(),
        "sources": dict(Counter(row["source"] for row in cases)),
        "metrics": prediction_metrics(cases, payload.label_scheme),
        "by_kind": {kind: prediction_metrics([row for row in cases if row["kind"] == kind], payload.label_scheme) for kind in sorted({row["kind"] for row in cases})},
        "cases": cases,
    }
