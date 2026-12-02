"""Guard model selection against leakage and screenshot preprocessing drift."""
import csv

import pytest
from PIL import Image

from backend.app.ai.image_preprocessing import image_transform
from backend.app.ai.train_image_model import load_manifest


def manifest(tmp_path, *, shared_source=False, duplicate_validation=False):
    rows = []
    for split in ('train', 'validation', 'test'):
        for label, color in (('legitimate', 'white'), ('phishing', 'black')):
            filename = f'{split}-{label}.png'
            # Test rows intentionally have no files: selection must not read them.
            if split != 'test':
                Image.new('RGB', (10 if split == 'train' or duplicate_validation else 11, 10), color).save(tmp_path / filename)
            rows.append({'path': filename, 'label': label,
                         'source': label if shared_source else f'{split}-{label}',
                         'template_id': f'{split}-{label}', 'split': split})
    path = tmp_path / 'manifest.csv'
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_model_selection_does_not_open_test_images(tmp_path):
    path = manifest(tmp_path)
    rows = load_manifest(tmp_path, path)
    assert len(rows) == 4
    assert {row['split'] for row in rows} == {'train', 'validation'}


def test_model_selection_rejects_shared_sources(tmp_path):
    path = manifest(tmp_path, shared_source=True)
    with pytest.raises(ValueError, match='source crosses splits'):
        load_manifest(tmp_path, path)


def test_model_selection_rejects_duplicate_train_validation_images(tmp_path):
    path = manifest(tmp_path, duplicate_validation=True)
    with pytest.raises(ValueError, match='Duplicate image'):
        load_manifest(tmp_path, path)


def test_full_frame_preserves_evidence_on_both_sides():
    image = Image.new('RGB', (1920, 1080), 'white')
    image.paste('red', (0, 0, 200, 1080))
    image.paste('blue', (1720, 0, 1920, 1080))
    tensor = image_transform('full_frame')(image)
    assert tensor.shape == (3, 224, 224)
    assert float(tensor[0, 100, 0]) > float(tensor[2, 100, 0])
    assert float(tensor[2, 100, -1]) > float(tensor[0, 100, -1])


def test_unknown_preprocessing_is_rejected():
    with pytest.raises(ValueError, match='Unknown image preprocessing'):
        image_transform('unknown')


def test_checkpoint_metadata_and_replacement_are_loaded(tmp_path, monkeypatch):
    import os
    import torch
    from torchvision import models
    from backend.app.ai import phishing_model

    class TinyNetwork(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.fc = torch.nn.Linear(512, 2)

    monkeypatch.setattr(models, 'resnet18', lambda **kwargs: TinyNetwork())
    monkeypatch.setattr(phishing_model, '_classifier', None)
    monkeypatch.setattr(phishing_model, '_classifier_signature', None)
    monkeypatch.setattr(phishing_model, '_classifier_load_error', '')
    path = tmp_path / 'model.pt'
    monkeypatch.setattr(phishing_model, 'MODEL_PATH', path)
    checkpoint = {'model_state': TinyNetwork().state_dict(),
                  'class_to_idx': {'legitimate': 0, 'phishing': 1}}
    torch.save(checkpoint, path)
    first = phishing_model._load_classifier()
    assert first[0].inference_temperature == 1.8
    assert phishing_model._load_classifier() is first

    before = path.stat().st_mtime_ns
    checkpoint.update(preprocessing='full_frame', temperature=2.5)
    torch.save(checkpoint, path)
    os.utime(path, ns=(before + 1_000_000_000, before + 1_000_000_000))
    second = phishing_model._load_classifier()
    assert second is not first
    assert second[0].inference_temperature == 2.5
    assert second[2](Image.new('RGB', (1920, 1080))).shape == (3, 224, 224)


def test_rbf_torch_scores_match_sklearn_and_preserve_gradients():
    import numpy as np
    import torch
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    from backend.app.ai.image_rbf_head import RBFHead

    random = np.random.default_rng(42)
    features = random.normal(size=(40, 8)).astype('float32')
    labels = (features[:, 0] * features[:, 1] > 0).astype(int)
    scaler = StandardScaler().fit(features)
    classifier = SVC(C=2, gamma=.1).fit(scaler.transform(features), labels)
    head = RBFHead(classifier.support_vectors_, classifier.dual_coef_[0], classifier.intercept_[0],
                   scaler.mean_, scaler.scale_, classifier._gamma)
    tensor = torch.tensor(features[:5], requires_grad=True)
    scores = head(tensor)
    assert np.allclose((scores[:, 1] - scores[:, 0]).detach().numpy(),
                       classifier.decision_function(scaler.transform(features[:5])), atol=1e-5)
    scores[:, 1].sum().backward()
    assert torch.isfinite(tensor.grad).all()
    assert tensor.grad.abs().sum() > 0


def test_rbf_checkpoint_can_be_reused_as_training_backbone():
    import torch
    from torchvision.models import resnet18
    from backend.app.ai.image_rbf_head import RBFHead
    from backend.app.ai.train_image_model import model_from_checkpoint

    model = resnet18(weights=None)
    model.fc = RBFHead(torch.zeros(2, 512), torch.tensor([-1., 1.]), 0.,
                       torch.zeros(512), torch.ones(512), .01)
    checkpoint = {'model_state': model.state_dict(), 'head_type': 'rbf'}
    loaded = model_from_checkpoint(checkpoint)
    assert isinstance(loaded.fc, RBFHead)
    assert torch.equal(loaded.fc.support_vectors, model.fc.support_vectors)
