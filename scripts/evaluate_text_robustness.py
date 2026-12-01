"""Reproducible independent-text evaluation. Never invent real-world accuracy."""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sklearn.metrics import f1_score, recall_score, confusion_matrix
from backend.app.services.analysis import analyze_content_payload
from backend.app.risk.text_normalizer import remove_vietnamese_diacritics


def variants(text):
    return {'original': text, 'no_diacritics': remove_vietnamese_diacritics(text),
            'zero_width': '\u200b'.join(text),
            'letter_separation': ' '.join('.'.join(word) if word.isalpha() and len(word) >= 4 else word for word in text.split())}


def evaluate(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        records = list(csv.DictReader(handle))
    if not records:
        raise ValueError('Empty evaluation dataset')
    for row in records:
        label = str(row.get('label_id', row.get('label', ''))).lower()
        if label not in {'0', '1', 'scam', 'legitimate'}:
            raise ValueError(f'Unknown label: {label}')
        row['_y'] = int(label in {'1', 'scam'})
    results = {}
    for variant in variants(''):
        truth, predicted = [], []
        for row in records:
            truth.append(row['_y'])
            payload = analyze_content_payload(variants(row['message'])[variant])
            predicted.append(int(payload['risk_score'] >= 25))
        tn, fp, fn, tp = confusion_matrix(truth, predicted, labels=[0, 1]).ravel()
        results[variant] = {'macro_f1': float(f1_score(truth, predicted, average='macro', zero_division=0)),
            'scam_recall': float(recall_score(truth, predicted, zero_division=0)),
            'false_alarm_rate': float(fp / (fp + tn)) if fp + tn else None,
            'confusion_matrix': [[int(tn), int(fp)], [int(fn), int(tp)]]}
    for result in results.values():
        result['macro_f1_delta_from_original'] = result['macro_f1'] - results['original']['macro_f1']
    return {'dataset': str(path), 'samples': len(records), 'positive_threshold': 25,
            'data_origins': sorted({row.get('origin', 'unverified_external') for row in records}),
            'scope': 'Results apply only to the supplied dataset; synthetic fixtures do not establish field accuracy.',
            'variants': results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dataset', type=Path, default=ROOT / 'datasets/vietnamese_sms/test.csv')
    parser.add_argument('--out', type=Path, default=ROOT / '.codex-work/text-robustness.json')
    args = parser.parse_args()
    result = evaluate(args.dataset)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True, indent=2))
