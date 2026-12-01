"""Train the local Vietnamese scam text classifier on anonymized CSV splits.

Usage::

    python -m backend.app.ai.train_vn_text_model
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from backend.app.risk.text_normalizer import normalize_for_scam_detection


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "datasets" / "vietnamese_sms"
DEFAULT_MODEL_OUT = PROJECT_ROOT / "models" / "vn_scam_text_tfidf.joblib"
DEFAULT_METRICS_OUT = PROJECT_ROOT / "models" / "vn_scam_text_tfidf.metrics.json"


def _prepare_feature_text(raw: str) -> str:
    norm = normalize_for_scam_detection(raw)
    return f"{norm.cleaned_text}\n{norm.normalized_ascii}".strip()


def _load_split(csv_path: Path) -> tuple[list[str], list[int], list[str]]:
    texts: list[str] = []
    labels: list[int] = []
    scam_types: list[str] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            msg = (row.get("message") or "").strip()
            if not msg:
                continue
            raw_label = str(row.get("label_id") if row.get("label_id") is not None else row.get("label") or "0").strip().lower()
            if raw_label not in {'0', '1', 'legitimate', 'scam', 'spam', 'phishing'}:
                raise ValueError(f'Unknown label in {csv_path.name}: {raw_label}')
            y = 1 if raw_label in {"1", "scam", "spam", "phishing"} else 0
            texts.append(_prepare_feature_text(msg))
            labels.append(y)
            scam_types.append((row.get("scam_type") or ("phishing" if y == 1 else "none")).strip())
    return texts, labels, scam_types


def _build_vectorizer() -> FeatureUnion:
    return FeatureUnion([
        (
            "word_tfidf",
            TfidfVectorizer(
                ngram_range=(1, 2),
                min_df=1,
                max_features=20000,
                sublinear_tf=True,
            ),
        ),
        (
            "char_tfidf",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                min_df=1,
                max_features=30000,
                sublinear_tf=True,
            ),
        ),
    ])


def train_and_evaluate(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    model_out: Path = DEFAULT_MODEL_OUT,
    metrics_out: Path = DEFAULT_METRICS_OUT,
) -> dict:
    train_csv = dataset_dir / "train.csv"
    val_csv = dataset_dir / "validation.csv"
    test_csv = dataset_dir / "test.csv"
    if not train_csv.is_file() or not test_csv.is_file():
        raise FileNotFoundError(
            f"Missing train/test CSV in {dataset_dir}. Run scripts/build_vietnamese_scam_dataset.py first."
        )

    # Validate the actual input CSVs, even when the builder was not used.
    source_splits, seen = {}, []
    origins = set()
    for name in ('train', 'validation', 'test'):
        path = dataset_dir / f'{name}.csv'
        if not path.is_file():
            continue
        with path.open(encoding='utf-8-sig', newline='') as handle:
            for row in csv.DictReader(handle):
                source = row.get('source', '').strip()
                if not source:
                    raise ValueError('Dataset requires a source group for leakage checks')
                if source_splits.setdefault(source, name) != name:
                    raise ValueError(f'Source leakage: {source}')
                fingerprint = re.sub(r'\W+', '', normalize_for_scam_detection(row.get('message', '')).normalized_ascii)
                if not fingerprint:
                    raise ValueError('Empty message in training data')
                for old_split, old in seen:
                    if old_split != name and (old == fingerprint or SequenceMatcher(None, old, fingerprint, autojunk=False).ratio() >= .92):
                        raise ValueError(f'Duplicate or near-duplicate across {old_split}/{name}')
                seen.append((name, fingerprint))
                origins.add(row.get('origin', 'unverified_external'))
    x_train, y_train, types_train = _load_split(train_csv)
    if val_csv.is_file():
        x_val, y_val, types_val = _load_split(val_csv)
    else:
        x_val, y_val, types_val = [], [], []
    x_test, y_test, _types_test = _load_split(test_csv)

    # Hold validation out of fitting and calibration. Never tune on test.
    fit_x, fit_y, fit_types = x_train, y_train, types_train

    binary_pipeline = Pipeline([
        ("features", _build_vectorizer()),
        (
            "clf",
            CalibratedClassifierCV(
                estimator=LinearSVC(C=1.0, class_weight="balanced", random_state=42),
                cv=3,
                method="sigmoid",
            ),
        ),
    ])
    binary_pipeline.fit(fit_x, fit_y)

    scam_only_x = [text for text, label in zip(fit_x, fit_y) if label == 1]
    scam_only_types = [stype for stype, label in zip(fit_types, fit_y) if label == 1 and stype != "none"]
    type_pipeline = None
    if len(set(scam_only_types)) >= 2 and len(scam_only_x) == len(scam_only_types):
        type_pipeline = Pipeline([
            ("features", _build_vectorizer()),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ])
        type_pipeline.fit(scam_only_x, scam_only_types)

    test_probs = binary_pipeline.predict_proba(x_test)[:, 1]
    test_preds = [1 if p >= 0.55 else 0 for p in test_probs]

    cm = confusion_matrix(y_test, test_preds, labels=[0, 1]).tolist()
    tn, fp = cm[0]
    fn, tp = cm[1]
    metrics = {
        "model_name": "vn_scam_text_tfidf_v1",
        "evaluation_scope": "synthetic_fixture_only" if origins == {'synthetic_fixture'} else 'requires_independent_data_review',
        "limitations": ['Small baseline; these metrics do not establish real-world Vietnamese scam accuracy.',
                        'Validation and test are held out; calibration uses training folds only.'],
        "counts": {
            "train": len(x_train),
            "validation": len(x_val),
            "test": len(x_test),
        },
        "test_metrics": {
            "macro_f1": round(float(f1_score(y_test, test_preds, average="macro")), 4),
            "scam_recall": round(float(recall_score(y_test, test_preds, zero_division=0)), 4),
            "scam_precision": round(float(precision_score(y_test, test_preds, zero_division=0)), 4),
            "balanced_accuracy": round(float(balanced_accuracy_score(y_test, test_preds)), 4),
            "false_alarm_rate": round(fp / max(fp + tn, 1), 4),
            "confusion_matrix": cm,
        },
    }

    model_out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model_name": "vn_scam_text_tfidf_v1",
            "binary_model": binary_pipeline,
            "type_model": type_pipeline,
            "metrics": metrics["test_metrics"],
            "evaluation_scope": metrics['evaluation_scope'],
        },
        model_out,
    )
    metrics_out.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Vietnamese scam text classifier")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--model-out", type=Path, default=DEFAULT_MODEL_OUT)
    parser.add_argument("--metrics-out", type=Path, default=DEFAULT_METRICS_OUT)
    args = parser.parse_args()
    result = train_and_evaluate(args.dataset_dir, args.model_out, args.metrics_out)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
