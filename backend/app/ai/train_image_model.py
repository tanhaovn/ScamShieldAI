"""Improve a cached ResNet18 head using only train/validation manifest rows.

No test image or test label is loaded for model selection. The candidate is
written separately; promotion and final holdout evaluation are explicit steps.
"""
import argparse
import copy
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from torch.utils.data import DataLoader, Dataset
from torchvision.models import resnet18

from backend.app.ai.image_preprocessing import image_transform
from backend.app.ai.image_rbf_head import RBFHead, head_from_state


def model_from_checkpoint(checkpoint):
    model = resnet18(weights=None)
    model.fc = (head_from_state(checkpoint['model_state']) if checkpoint.get('head_type') == 'rbf'
                else torch.nn.Linear(512, 2))
    model.load_state_dict(checkpoint['model_state'])
    return model


def metrics(truth, predicted):
    tn, fp, fn, tp = confusion_matrix(truth, predicted, labels=[0, 1]).ravel()
    return {'accuracy': float(accuracy_score(truth, predicted)),
            'balanced_accuracy': float(balanced_accuracy_score(truth, predicted)),
            'macro_f1': float(f1_score(truth, predicted, average='macro', zero_division=0)),
            'scam_recall': float(tp / (tp + fn)),
            'false_alarm_rate': float(fp / (fp + tn)),
            'confusion_matrix': [[int(tn), int(fp)], [int(fn), int(tp)]]}


def load_manifest(dataset, manifest):
    with manifest.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    groups = {'source': {}, 'template_id': {}, 'path': {}}
    for row in rows:
        if row['split'] not in {'train', 'validation', 'test'} or row['label'] not in {'legitimate', 'phishing'}:
            raise ValueError(f'Invalid manifest row: {row}')
        for column, seen in groups.items():
            value = row[column].strip()
            if not value:
                raise ValueError(f'Missing {column}')
            if value in seen and seen[value] != row['split']:
                raise ValueError(f'{column} crosses splits: {value}')
            seen[value] = row['split']
    # Do not open test images. Check exact duplicate files within the data used
    # here; test-split hash auditing is a separate evaluation step.
    hashes = {}
    selected = [r for r in rows if r['split'] != 'test']
    for row in selected:
        path = (dataset / row['path']).resolve()
        if not path.is_relative_to(dataset.resolve()):
            raise ValueError('Image path escapes dataset directory')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in hashes and hashes[digest] != row['split']:
            raise ValueError('Duplicate image across training and validation')
        hashes[digest] = row['split']
    for split in ('train', 'validation'):
        if {r['label'] for r in selected if r['split'] == split} != {'legitimate', 'phishing'}:
            raise ValueError(f'{split} must contain both classes')
    return selected


class Screenshots(Dataset):
    def __init__(self, root, rows, mode):
        self.root, self.rows, self.transform = root, rows, image_transform(mode)

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        with Image.open(self.root / row['path']) as image:
            tensor = self.transform(image.convert('RGB'))
        return tensor, int(row['label'] == 'phishing')


def main(args):
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    np.random.seed(42)
    rows = load_manifest(args.dataset, args.manifest)
    checkpoint = torch.load(args.checkpoint, map_location='cpu', weights_only=False)
    if checkpoint['class_to_idx'] != {'legitimate': 0, 'phishing': 1}:
        raise ValueError('Unexpected checkpoint class mapping')
    model = model_from_checkpoint(checkpoint)
    model.eval()
    original_head = copy.deepcopy(model.fc)
    model.fc = torch.nn.Identity()
    train_mask = np.array([r['split'] == 'train' for r in rows])
    validation_mask = ~train_mask
    trials, best = [], None
    for mode in ('center_crop', 'full_frame'):
        loader = DataLoader(Screenshots(args.dataset, rows, mode), batch_size=16,
                            shuffle=False, num_workers=0)
        features, labels = [], []
        with torch.inference_mode():
            for index, (images, target) in enumerate(loader):
                features.append(model(images).numpy())
                labels.extend(target.tolist())
                if index % 15 == 0:
                    print(f'features {mode}: {min((index + 1) * 16, len(rows))}/{len(rows)}', flush=True)
        features, labels = np.concatenate(features), np.array(labels)
        scaler = StandardScaler().fit(features[train_mask])
        train_x = scaler.transform(features[train_mask])
        val_x = scaler.transform(features[validation_mask])
        if mode == checkpoint.get('preprocessing', 'center_crop'):
            with torch.inference_mode():
                predicted = original_head(torch.from_numpy(features[validation_mask])).argmax(1).numpy()
            baseline = metrics(labels[validation_mask], predicted)
            print('baseline validation: ' + json.dumps(baseline), flush=True)
        for penalty in (.001, .01, .1, 1., 10.):
            classifier = LogisticRegression(C=penalty, class_weight='balanced', max_iter=2000,
                                            random_state=42).fit(train_x, labels[train_mask])
            validation = metrics(labels[validation_mask], classifier.predict(val_x))
            trial = {'preprocessing': mode, 'C': penalty, 'validation': validation}
            trials.append(trial)
            print(json.dumps(trial), flush=True)
            if best is None or validation['macro_f1'] > best['validation']['macro_f1']:
                # Fold standardization into a normal ResNet linear head. The
                # runtime and Grad-CAM can keep using the same architecture.
                weight = classifier.coef_[0] / scaler.scale_
                bias = classifier.intercept_[0] - np.dot(weight, scaler.mean_)
                state = {k: v.clone() for k, v in checkpoint['model_state'].items() if not k.startswith('fc.')}
                state['fc.weight'] = torch.tensor(np.stack([-weight / 2, weight / 2]), dtype=torch.float32)
                state['fc.bias'] = torch.tensor([-bias / 2, bias / 2], dtype=torch.float32)
                # Calibrate only on validation; temperature changes confidence
                # without changing class labels or fitting against test labels.
                val_logits = classifier.decision_function(val_x)
                temperatures = (.5, .75, 1., 1.5, 2., 3., 4.)
                losses = [float(np.mean(np.logaddexp(0, val_logits / t)
                          - labels[validation_mask] * val_logits / t)) for t in temperatures]
                temperature = temperatures[int(np.argmin(losses))]
                best = {**trial, 'state': state, 'temperature': temperature,
                        'validation_log_loss': min(losses)}
    report = {'selection_metric': 'validation_macro_f1', 'seed': 42,
              'counts': {'train': int(train_mask.sum()), 'validation': int(validation_mask.sum())},
              'baseline_validation': baseline, 'trials': trials,
              'selected': {k: v for k, v in best.items() if k != 'state'},
              'test_used_for_selection': False,
              'manifest_sha256': hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
              'base_checkpoint_sha256': hashlib.sha256(args.checkpoint.read_bytes()).hexdigest()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({'model_state': best['state'], 'class_to_idx': checkpoint['class_to_idx'],
                'preprocessing': best['preprocessing'], 'temperature': best['temperature'],
                'dataset_manifest': str(args.manifest), 'selection_metric': 'validation_macro_f1',
                'validation_metrics': best['validation'], 'training_report': report}, args.out)
    args.out.with_suffix('.metrics.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('candidate saved: ' + str(args.out), flush=True)


def finetune(args):
    """Unfreeze only the last residual block; select epochs on validation."""
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    np.random.seed(42)
    rows = load_manifest(args.dataset, args.manifest)
    checkpoint = torch.load(args.checkpoint, map_location='cpu', weights_only=False)
    if checkpoint['class_to_idx'] != {'legitimate': 0, 'phishing': 1}:
        raise ValueError('Unexpected checkpoint class mapping')
    if args.epochs < 1:
        raise ValueError('Fine tuning requires at least one epoch')
    mode = checkpoint.get('preprocessing', 'center_crop')
    model = model_from_checkpoint(checkpoint)
    for name, parameter in model.named_parameters():
        parameter.requires_grad = name.startswith(('layer4.', 'fc.'))
    train_rows = [r for r in rows if r['split'] == 'train']
    val_rows = [r for r in rows if r['split'] == 'validation']
    train_loader = DataLoader(Screenshots(args.dataset, train_rows, mode), batch_size=16,
                              shuffle=True, num_workers=0, generator=torch.Generator().manual_seed(42))
    val_loader = DataLoader(Screenshots(args.dataset, val_rows, mode), batch_size=16,
                            shuffle=False, num_workers=0)
    counts = np.bincount([int(r['label'] == 'phishing') for r in train_rows])
    criterion = torch.nn.CrossEntropyLoss(weight=torch.tensor(len(train_rows) / (2 * counts), dtype=torch.float32),
                                          label_smoothing=.05)
    optimizer = torch.optim.AdamW([
        {'params': model.layer4.parameters(), 'lr': 1e-4},
        {'params': model.fc.parameters(), 'lr': 3e-4},
    ], weight_decay=1e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    def validate():
        model.eval()
        logits, targets = [], []
        with torch.inference_mode():
            for images, target in val_loader:
                logits.append(model(images))
                targets.append(target)
        logits, targets = torch.cat(logits), torch.cat(targets)
        return metrics(targets.numpy(), logits.argmax(1).numpy()), logits, targets

    best_metrics, best_logits, best_targets = validate()
    baseline = best_metrics
    best_state = copy.deepcopy(model.state_dict())
    best_epoch, history = 0, []
    for epoch in range(1, args.epochs + 1):
        # Keep pretrained batch-normalization statistics fixed on this small
        # dataset. Gradients still update layer4 and the classification head.
        model.eval()
        total_loss = 0.
        for index, (images, target) in enumerate(train_loader):
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(images), target)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.)
            optimizer.step()
            total_loss += float(loss.detach()) * len(images)
            if index % 15 == 0:
                print(f'epoch {epoch}/{args.epochs}: {min((index + 1) * 16, len(train_rows))}/{len(train_rows)}', flush=True)
        scheduler.step()
        validation, logits, targets = validate()
        history.append({'epoch': epoch, 'train_loss': total_loss / len(train_rows), 'validation': validation})
        print(json.dumps(history[-1]), flush=True)
        if validation['macro_f1'] > best_metrics['macro_f1']:
            best_metrics, best_logits, best_targets = validation, logits, targets
            best_state, best_epoch = copy.deepcopy(model.state_dict()), epoch
    temperatures = (.5, .75, 1., 1.5, 2., 3., 4.)
    losses = [float(torch.nn.functional.cross_entropy(best_logits / t, best_targets)) for t in temperatures]
    temperature = temperatures[int(np.argmin(losses))]
    report = {'selection_metric': 'validation_macro_f1', 'seed': 42, 'preprocessing': mode,
              'baseline_validation': baseline, 'epochs': history, 'selected_epoch': best_epoch,
              'selected_validation': best_metrics, 'temperature': temperature,
              'validation_log_loss': min(losses), 'test_used_for_selection': False,
              'counts': {'train': len(train_rows), 'validation': len(val_rows)},
              'manifest_sha256': hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
              'base_checkpoint_sha256': hashlib.sha256(args.checkpoint.read_bytes()).hexdigest()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({'model_state': best_state, 'class_to_idx': checkpoint['class_to_idx'],
                'head_type': checkpoint.get('head_type', 'linear'),
                'preprocessing': mode, 'temperature': temperature,
                'dataset_manifest': str(args.manifest), 'selection_metric': 'validation_macro_f1',
                'validation_metrics': best_metrics, 'training_report': report}, args.out)
    args.out.with_suffix('.metrics.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('fine-tuned candidate saved: ' + str(args.out), flush=True)


def train_rbf(args):
    torch.set_num_threads(args.threads)
    torch.manual_seed(42)
    rows = load_manifest(args.dataset, args.manifest)
    checkpoint = torch.load(args.checkpoint, map_location='cpu', weights_only=False)
    if checkpoint['class_to_idx'] != {'legitimate': 0, 'phishing': 1}:
        raise ValueError('Unexpected checkpoint class mapping')
    mode = checkpoint.get('preprocessing', 'center_crop')
    model = model_from_checkpoint(checkpoint)
    model.eval()
    model.fc = torch.nn.Identity()
    features, labels = [], []
    cached_count = 0
    if args.feature_cache:
        cache_report = json.loads(args.feature_cache.with_name(
            args.feature_cache.name.replace('.features.npz', '.metrics.json')).read_text(encoding='utf-8'))
        if cache_report['base_checkpoint_sha256'] != hashlib.sha256(args.checkpoint.read_bytes()).hexdigest():
            raise ValueError('Feature cache belongs to a different checkpoint')
        if cache_report['manifest_sha256'] != hashlib.sha256(args.cache_manifest.read_bytes()).hexdigest():
            raise ValueError('Cached manifest has changed')
        cached_rows = load_manifest(args.dataset, args.cache_manifest)
        if rows[:len(cached_rows)] != cached_rows:
            raise ValueError('Feature cache rows do not match the new manifest prefix')
        with np.load(args.feature_cache, allow_pickle=False) as cached:
            if len(cached['features']) != len(cached_rows):
                raise ValueError('Feature cache row count is inconsistent')
            features.append(cached['features'].copy())
            labels.extend(cached['labels'].tolist())
        cached_count = len(cached_rows)
        print(f'Reusing {cached_count} verified feature rows', flush=True)
    loader = DataLoader(Screenshots(args.dataset, rows[cached_count:], mode), batch_size=16, shuffle=False)
    with torch.inference_mode():
        for index, (images, targets) in enumerate(loader):
            features.append(model(images).numpy())
            labels.extend(targets.tolist())
            if index % 20 == 0:
                print(f'RBF features: {min(cached_count + (index + 1) * 16, len(rows))}/{len(rows)}', flush=True)
    features, labels = np.concatenate(features), np.array(labels)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out.with_suffix('.features.npz'), features=features, labels=labels,
                        splits=np.array([r['split'] for r in rows]))
    train = np.array([r['split'] == 'train' for r in rows])
    val = ~train
    scaler = StandardScaler().fit(features[train])
    train_x, val_x = scaler.transform(features[train]), scaler.transform(features[val])
    trials, best = [], None
    for penalty in (.1, 1., 10., 100.):
        for multiplier in (.1, 1., 10.):
            gamma = multiplier / features.shape[1]
            classifier = SVC(C=penalty, gamma=gamma, class_weight='balanced').fit(train_x, labels[train])
            validation = metrics(labels[val], classifier.predict(val_x))
            trial = {'C': penalty, 'gamma': gamma, 'validation': validation}
            trials.append(trial)
            print(json.dumps(trial), flush=True)
            if best is None or validation['macro_f1'] > best['validation']['macro_f1']:
                head = RBFHead(classifier.support_vectors_, classifier.dual_coef_[0], classifier.intercept_[0],
                               scaler.mean_, scaler.scale_, gamma)
                with torch.inference_mode():
                    logits = head(torch.from_numpy(features[val]))
                    # Check exported Torch scores against the fitted estimator.
                    exported = (logits[:, 1] - logits[:, 0]).numpy()
                    if not np.allclose(exported, classifier.decision_function(val_x), atol=5e-4):
                        raise ValueError('RBF export differs from fitted model')
                    temperatures = (.25, .5, .75, 1., 1.5, 2., 3., 4.)
                    losses = [float(torch.nn.functional.cross_entropy(logits / t, torch.from_numpy(labels[val])))
                              for t in temperatures]
                best = {**trial, 'head': head, 'temperature': temperatures[int(np.argmin(losses))],
                        'validation_log_loss': min(losses), 'support_vectors': len(classifier.support_)}
    state = model.state_dict()
    state.update({'fc.' + key: value for key, value in best['head'].state_dict().items()})
    report = {'selection_metric': 'validation_macro_f1', 'head_type': 'rbf',
              'selected': {k: v for k, v in best.items() if k != 'head'}, 'trials': trials,
              'counts': {'train': int(train.sum()), 'validation': int(val.sum())},
              'test_used_for_selection': False,
              'manifest_sha256': hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
              'base_checkpoint_sha256': hashlib.sha256(args.checkpoint.read_bytes()).hexdigest()}
    torch.save({'model_state': state, 'class_to_idx': checkpoint['class_to_idx'],
                'head_type': 'rbf', 'preprocessing': mode, 'temperature': best['temperature'],
                'dataset_manifest': str(args.manifest), 'selection_metric': 'validation_macro_f1',
                'validation_metrics': best['validation'], 'training_report': report}, args.out)
    args.out.with_suffix('.metrics.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('RBF candidate saved: ' + str(args.out), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path('phishing_dataset'))
    parser.add_argument('--manifest', type=Path, default=Path('phishing_dataset/manifest.csv'))
    parser.add_argument('--checkpoint', type=Path, default=Path('models/phishing_resnet18.pt'))
    parser.add_argument('--out', type=Path, default=Path('.codex-work/image-model-upgrade/candidate.pt'))
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--finetune-only', action='store_true')
    parser.add_argument('--rbf-only', action='store_true')
    parser.add_argument('--feature-cache', type=Path)
    parser.add_argument('--cache-manifest', type=Path, default=Path('phishing_dataset/manifest.csv'))
    parser.add_argument('--epochs', type=int, default=4)
    args = parser.parse_args()
    if args.rbf_only and args.finetune_only:
        parser.error('Choose only one training stage')
    train_rbf(args) if args.rbf_only else finetune(args) if args.finetune_only else main(args)
