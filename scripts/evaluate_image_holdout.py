"""Recheck the cached image classifier on the manifest test split only.

This measures ResNet18 alone, not the complete OCR/URL/vision pipeline.
No fitting, threshold selection, downloads, or Grad-CAM writes are performed.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch
from PIL import Image
from sklearn.metrics import accuracy_score, balanced_accuracy_score, brier_score_loss, confusion_matrix, f1_score, log_loss
from backend.app.ai import phishing_model


def evaluate(checkpoint=None, manifest=None):
    torch.set_num_threads(2)
    if checkpoint is not None:
        phishing_model.MODEL_PATH = checkpoint
    loaded = phishing_model._load_classifier()
    if loaded is None:
        raise RuntimeError('Local image classifier could not be loaded')
    model, classes, transform = loaded
    manifest = manifest or ROOT / 'phishing_dataset/manifest.csv'
    with manifest.open(encoding='utf-8-sig', newline='') as handle:
        samples = [row for row in csv.DictReader(handle) if row['split'] == 'test']
    if not samples:
        raise ValueError('No test samples in the image manifest')
    rows = []
    for sample in samples:
        with Image.open(ROOT / 'phishing_dataset' / sample['path']) as image:
            tensor = transform(image.convert('RGB')).unsqueeze(0)
        with torch.inference_mode():
            probability = float(torch.softmax(model(tensor) / model.inference_temperature, dim=1)[0, classes['phishing']])
        rows.append({'file': sample['path'], 'expected': int(sample['label'] == 'phishing'),
                     'predicted': int(probability >= .5), 'probability': probability,
                     'cohort': 'additional_benign' if sample['source'].startswith('extra_') else 'original_test'})
    truth = [row['expected'] for row in rows]
    predicted = [row['predicted'] for row in rows]
    probabilities = [row['probability'] for row in rows]
    tn, fp, fn, tp = confusion_matrix(truth, predicted, labels=[0, 1]).ravel()
    return {
        'scope': 'ResNet18 classifier only; existing manifest test split; not complete product accuracy.',
        'checkpoint': str(phishing_model.MODEL_PATH),
        'manifest': str(manifest),
        'samples': len(rows), 'threshold': .5,
        'accuracy': float(accuracy_score(truth, predicted)),
        'balanced_accuracy': float(balanced_accuracy_score(truth, predicted)),
        'macro_f1': float(f1_score(truth, predicted, average='macro', zero_division=0)),
        'log_loss': float(log_loss(truth, probabilities, labels=[0, 1])),
        'brier_score': float(brier_score_loss(truth, probabilities)),
        'scam_recall': float(tp / (tp + fn)) if tp + fn else None,
        'false_alarm_rate': float(fp / (fp + tn)) if fp + tn else None,
        'confusion_matrix': [[int(tn), int(fp)], [int(fn), int(tp)]],
        'cohorts': {cohort: {'samples': len(group),
                            'accuracy': sum(r['expected'] == r['predicted'] for r in group) / len(group),
                            'false_positives': sum(r['expected'] == 0 and r['predicted'] == 1 for r in group),
                            'false_negatives': sum(r['expected'] == 1 and r['predicted'] == 0 for r in group)}
                    for cohort in sorted({r['cohort'] for r in rows})
                    if (group := [r for r in rows if r['cohort'] == cohort])},
        'rows': rows,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / '.codex-work/accuracy-image-holdout.json')
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--manifest', type=Path)
    args = parser.parse_args()
    report = evaluate(args.checkpoint, args.manifest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'rows'}, indent=2))
