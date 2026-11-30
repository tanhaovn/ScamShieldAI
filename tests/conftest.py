"""Keep test accounts, scans and API calls separate from local application data."""
import os
from pathlib import Path
import tempfile


_test_root = Path(__file__).resolve().parents[1] / '.codex-work' / 'tests'
_test_root.mkdir(parents=True, exist_ok=True)
_test_dir = Path(tempfile.mkdtemp(prefix='session-', dir=_test_root))
os.environ['DATABASE_URL'] = f"sqlite:///{(_test_dir / 'test.db').as_posix()}"
os.environ['UPLOAD_DIR'] = str(_test_dir / 'uploads')
os.environ['APP_ENV'] = 'development'
os.environ['ADMIN_EMAIL'] = 'test-admin@scamdetector.local'
os.environ['ADMIN_PASSWORD'] = 'TestAdminPass123!'
os.environ['JWT_SECRET'] = 'test-only-secret-for-isolated-pytest-database'
os.environ['GOOGLE_SAFE_BROWSING_API_KEY'] = ''
os.environ['USE_VLM_ANALYZER'] = 'false'
os.environ['USE_DEEPFAKE_MODEL'] = 'false'
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
