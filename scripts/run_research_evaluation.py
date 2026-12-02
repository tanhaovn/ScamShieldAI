"""Run the text/URL pipeline on a labelled CSV and export predictions for Admin.

No fitting or threshold tuning. No database writes. Only test rows are accepted.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.schemas.research import ResearchEvaluationInput
from backend.app.evaluation.research import build_research_report
from backend.app.core.config import APP_VERSION
from backend.app.services.runtime import GIT_COMMIT


def sample_hash(content):
    return hashlib.sha256(" ".join(content.casefold().split()).encode("utf-8")).hexdigest()


def load_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def content_of(row):
    return str(row.get("content") or row.get("message") or row.get("url") or "").strip()


def evaluate(path, analyzer, *, source, provenance="external_unverified", label_scheme="binary", training_paths=()):
    records = load_csv(path)
    if not 1 <= len(records) <= 10000:
        raise ValueError("Expected 1 to 10000 test samples")
    training_hashes = {sample_hash(content_of(row)) for training in training_paths for row in load_csv(training) if content_of(row)}
    labels = {"0": "an_toan", "legitimate": "an_toan", "safe": "an_toan", "1": "nguy_hiem", "scam": "nguy_hiem", "phishing": "nguy_hiem", **{value: value for value in ("an_toan", "nghi_ngo", "nguy_hiem")}}
    cases, seen = [], set()
    for index, row in enumerate(records, 1):
        if row.get("split", "").strip().lower() != "test":
            raise ValueError(f"Row {index}: split must explicitly be test")
        content = content_of(row)
        if not content:
            raise ValueError(f"Row {index}: empty content")
        digest = sample_hash(content)
        if digest in seen or digest in training_hashes:
            raise ValueError(f"Row {index}: duplicate content or overlap with supplied training data")
        seen.add(digest)
        if row.get("origin", "").lower().startswith("synthetic"):
            provenance = "synthetic_fixture"
        expected = labels.get(str(row.get("expected") or row.get("label") or row.get("label_id") or "").lower())
        kind = row.get("kind") or ("url" if row.get("url") else "text")
        if expected is None or kind not in {"text", "url"}:
            raise ValueError(f"Row {index}: unsupported label or kind")
        result = analyzer(content)
        predicted = result.get("risk_level")
        if predicted not in {"an_toan", "nghi_ngo", "nguy_hiem"}:
            raise ValueError(f"Row {index}: pipeline did not return a valid classification")
        cases.append({"id": str(row.get("id") or row.get("message_id") or index), "kind": kind, "expected": expected, "predicted": predicted, "source": row.get("source") or source, "sample_sha256": digest})
    code_hash = hashlib.sha256((ROOT / 'backend/app/services/analysis.py').read_bytes()).hexdigest()[:16]
    payload = ResearchEvaluationInput(dataset_name=path.stem, source=source, provenance=provenance, label_scheme=label_scheme, detector_version=f"{APP_VERSION}@{GIT_COMMIT}; analysis.py sha256:{code_hash}", cases=cases)
    report = build_research_report(payload)
    report["input_file_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report["training_overlap_check"] = {"files_supplied": len(training_paths), "exact_normalized_overlap": 0 if training_paths else None, "scope": "Exact normalized text overlap only; does not rule out near duplicates or source leakage."}
    return payload.model_dump(), report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--provenance", choices=["synthetic_fixture", "external_unverified", "declared_holdout"], default="external_unverified")
    parser.add_argument("--label-scheme", choices=["binary", "three_class"], default="binary")
    parser.add_argument("--training-dataset", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    from backend.app.services.analysis import analyze_content_payload
    payload, report = evaluate(args.dataset, analyze_content_payload, source=args.source, provenance=args.provenance, label_scheme=args.label_scheme, training_paths=args.training_dataset)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = args.out.with_name(args.out.stem + ".report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"samples": report["metrics"]["samples"], "provenance": report["provenance"], "metrics": report["metrics"], "import_file": str(args.out), "report_file": str(report_path)}, ensure_ascii=True))
