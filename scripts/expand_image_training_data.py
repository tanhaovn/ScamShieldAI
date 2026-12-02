"""Add deterministic, deduplicated benign examples; preserve existing splits."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def main(args):
    with args.manifest.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    groups = {str(Path(r['path']).parent).replace('\\', '/') for r in rows}
    seen = {hashlib.sha256((args.dataset / r['path']).read_bytes()).hexdigest() for r in rows}
    candidates = sorted(args.dataset.glob('legitimate/*/*.png'),
                        key=lambda p: hashlib.sha256(('image-upgrade-42:' + p.as_posix()).encode()).hexdigest())
    additional = []
    for path in candidates:
        relative = path.relative_to(args.dataset).as_posix()
        group = str(Path(relative).parent).replace('\\', '/')
        if group in groups:
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        groups.add(group)
        split = 'test' if len(additional) < args.holdout else 'train'
        additional.append({'path': relative, 'label': 'legitimate', 'source': 'extra_' + group,
                           'template_id': 'extra_' + group, 'split': split})
        if len(additional) == args.train + args.holdout:
            break
    if len(additional) != args.train + args.holdout:
        raise ValueError('Not enough deduplicated, unseen benign groups')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['path', 'label', 'source', 'template_id', 'split'])
        writer.writeheader()
        writer.writerows([*rows, *additional])
    report = {'existing_samples': len(rows), 'added_train_benign': args.train,
              'added_test_benign': args.holdout, 'seed': 42,
              'scope': 'Additional benign-only holdout measures false alarms, not scam recall.',
              'additional_samples': additional}
    args.out.with_suffix('.expansion.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'additional_samples'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path('phishing_dataset'))
    parser.add_argument('--manifest', type=Path, default=Path('phishing_dataset/manifest.csv'))
    parser.add_argument('--out', type=Path, default=Path('.codex-work/image-model-upgrade/expanded.csv'))
    parser.add_argument('--train', type=int, default=400)
    parser.add_argument('--holdout', type=int, default=100)
    main(parser.parse_args())
