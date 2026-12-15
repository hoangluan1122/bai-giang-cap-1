import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="bai-giang-test-")
os.environ["DATA_DIR"] = _tmp
os.environ["GEMINI_API_KEY"] = ""  # chặn .env thật: test luôn chạy demo hoặc mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture(scope="session")
def client():
    db.init_db()
    with TestClient(app) as c:
        yield c
