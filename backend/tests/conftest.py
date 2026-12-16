import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

# Use an isolated temporary SQLite DB for tests
_tmp_db = Path(tempfile.gettempdir()) / "neurotrace_test.db"
if _tmp_db.exists():
    _tmp_db.unlink()
os.environ["NEUROTRACE_DB_PATH"] = str(_tmp_db)
os.environ["NEUROTRACE_DATABASE_URL"] = f"sqlite:///{_tmp_db}"

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
    if _tmp_db.exists():
        try:
            _tmp_db.unlink()
        except OSError:
            pass
