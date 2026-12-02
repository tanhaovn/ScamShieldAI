import csv
import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.routers import research, feedback
from backend.app.core.security import create_token
from backend.app.db.database import Base, get_db
from backend.app.db.models import User, ScanHistory, ModelEvaluation, AiModel, ResearchEvaluation, SystemActivityLog
from backend.app.evaluation.research import prediction_metrics, build_research_report
from backend.app.schemas.research import ResearchEvaluationInput
from scripts.run_research_evaluation import evaluate


def example():
    truth = ['an_toan', 'an_toan', 'nghi_ngo', 'nghi_ngo', 'nguy_hiem', 'nguy_hiem']
    predictions = ['an_toan', 'nghi_ngo', 'nghi_ngo', 'nguy_hiem', 'an_toan', 'nguy_hiem']
    return {'dataset_name': 'labelled_test', 'source': 'consented-labelled-test', 'provenance': 'declared_holdout', 'label_scheme': 'three_class', 'cases': [dict(id=str(i), kind='text', source='test-source', expected=y, predicted=p, sample_sha256=hashlib.sha256(str(i).encode()).hexdigest()) for i, (y, p) in enumerate(zip(truth, predictions))]}


def test_metrics_against_hand_calculated_confusion_matrix():
    result = prediction_metrics(example()['cases'])
    assert result['macro_f1'] == .5
    assert result['binary'] == dict(true_positive=3, true_negative=1, false_positive=1, false_negative=1, recall=.75, false_alarm_rate=.5)
    assert result['per_class']['nghi_ngo']['support'] == 2
    assert result['confusion_matrix']['nguy_hiem']['an_toan'] == 1
    binary = prediction_metrics(example()['cases'], 'binary')
    assert binary['labels'] == ['an_toan', 'alert']
    assert binary['macro_f1'] == .625


def test_missing_classes_and_denominators_are_undefined_not_zero():
    row = dict(expected='an_toan', predicted='an_toan')
    result = prediction_metrics([row], 'binary')
    assert result['macro_f1'] is None and result['binary']['recall'] is None
    assert result['binary']['false_alarm_rate'] == 0
    result = prediction_metrics([dict(expected='nguy_hiem', predicted='nguy_hiem')])
    assert result['binary']['false_alarm_rate'] is None


def test_report_hashes_provenance_and_schema_validation():
    data = example()
    report = build_research_report(ResearchEvaluationInput(**data))
    data['cases'].reverse()
    reordered = build_research_report(ResearchEvaluationInput(**data))
    assert report['dataset_sha256'] == reordered['dataset_sha256']
    data['cases'][0]['predicted'] = 'an_toan'
    changed = build_research_report(ResearchEvaluationInput(**data))
    assert changed['dataset_sha256'] == report['dataset_sha256']
    assert changed['prediction_sha256'] != report['prediction_sha256']
    assert report['independence_verified'] is False
    data['cases'][0]['sample_sha256'] = data['cases'][1]['sample_sha256']
    with pytest.raises(ValidationError, match='Duplicate sample contents'):
        ResearchEvaluationInput(**data)
    with pytest.raises(ValidationError):
        ResearchEvaluationInput(**{**example(), 'macro_f1': 1})


@pytest.fixture
def api():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        admin = User(email='admin@test.local', role='admin', is_active=True, password_hash='unused')
        user = User(email='user@test.local', role='user', is_active=True, password_hash='unused')
        db.add_all([admin, user]); db.flush()
        scan = ScanHistory(user_id=user.id, image_url='', risk_score=70, risk_level='nguy_hiem')
        db.add(scan); db.flush()
        db.add(AiModel(id=1, version_name='legacy', is_active=True))
        db.flush()
        db.add(ModelEvaluation(ai_model_id=1, explanation_usefulness=.92))
        db.commit()
        ids = admin.id, user.id, scan.id
    app = FastAPI(); app.include_router(research.router); app.include_router(feedback.router)
    def override():
        with sessions() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        yield client, sessions, [{'Authorization': f'Bearer {create_token(uid)}'} for uid in ids[:2]], ids[2]
    engine.dispose()


def test_ratings_are_real_updatable_and_not_legacy_demo_values(api):
    client, _, headers, scan = api
    empty = client.get('/explanation-ratings/summary', headers=headers[0]).json()
    assert empty['count'] == 0 and empty['normalized_mean'] is None
    assert empty['mean_usefulness_1_to_5'] is None
    for value in [5, 1, 3]:
        assert client.post('/explanation-ratings', headers=headers[1], json={'scan_id': scan, 'usefulness': value}).status_code == 200
        summary = client.get('/explanation-ratings/summary', headers=headers[0]).json()
        assert summary['count'] == 1 and summary['mean_usefulness_1_to_5'] == value
        assert summary['normalized_mean'] == (value - 1) / 4
    assert summary['participants'] == summary['scans'] == 1
    assert summary['distribution']['3'] == 1
    assert client.get('/explanation-ratings/summary', headers=headers[1]).status_code == 403


def test_reports_are_admin_only_recalculated_persistent_and_exportable(api):
    client, sessions, headers, _ = api
    for path in ['/research-evaluations', '/research-evaluations/1']:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=headers[1]).status_code == 403
    assert client.post('/research-evaluations', headers=headers[1], json=example()).status_code == 403
    created = client.post('/research-evaluations', headers=headers[0], json=example())
    assert created.status_code == 201, created.text
    report = created.json()
    assert report['metrics']['macro_f1'] == .5
    assert report['explanation_ratings_at_import']['count'] == 0
    assert 'cases' not in report
    exported = client.get(f'/research-evaluations/{report["id"]}', headers=headers[0]).json()
    assert len(exported['cases']) == 6 and 'runtime_at_import' in exported
    assert client.get('/research-evaluations', headers=headers[0]).json()[0]['id'] == report['id']
    assert client.get('/research-evaluations/999', headers=headers[0]).status_code == 404
    with sessions() as db:
        assert db.query(ResearchEvaluation).count() == 1
        assert db.query(SystemActivityLog).one().action_type == 'research_evaluation_imported'


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['id', 'message', 'label', 'source', 'origin', 'split'])
        writer.writeheader(); writer.writerows(rows)


def test_cli_runs_predictions_flags_synthetic_and_detects_train_overlap(tmp_path):
    path, train = tmp_path / 'test.csv', tmp_path / 'train.csv'
    rows = [dict(id='1', message='Tin hợp lệ', label='0', source='fixture', origin='synthetic_fixture', split='test'), dict(id='2', message='Nội dung lừa đảo', label='1', source='fixture', origin='synthetic_fixture', split='test')]
    write_csv(path, rows)
    payload, report = evaluate(path, lambda text: {'risk_level': 'nguy_hiem' if text == rows[1]['message'] else 'an_toan'}, source='fixture', provenance='declared_holdout')
    assert payload['provenance'] == 'synthetic_fixture'
    assert report['metrics']['macro_f1'] == 1
    assert 'Nội dung' not in json.dumps(payload, ensure_ascii=False)
    write_csv(train, [{**rows[0], 'message': '  TIN HỢP LỆ ', 'split': 'train'}])
    with pytest.raises(ValueError, match='overlap'):
        evaluate(path, lambda _: {}, source='fixture', training_paths=[train])
    write_csv(path, [{**rows[0], 'split': 'train'}])
    with pytest.raises(ValueError, match='split'):
        evaluate(path, lambda _: {}, source='fixture')
