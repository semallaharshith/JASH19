import os
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

_TMP = tempfile.mkdtemp(prefix="bhashaguard-tests-")
os.environ["BHASHAGUARD_DB_PATH"] = str(Path(_TMP) / "test.db")
os.environ["BHASHAGUARD_UPLOAD_DIR"] = str(Path(_TMP) / "uploads")
os.environ["GROQ_API_KEY"] = ""
os.environ["GROQ_BACKOFF_BASE"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


def wait_completed(client, document_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.get(f"/api/documents/{document_id}/status").json()
        if status["status"] in ("completed", "failed"):
            return status
        time.sleep(0.1)
    raise AssertionError("analysis did not finish in time")


def upload_and_analyze(client, files, mode="single", language="auto"):
    response = client.post(
        "/api/documents/upload",
        files=[("files", f) for f in files],
        data={"mode": mode, "language": language})
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]
    response = client.post("/api/documents/analyze",
                           json={"document_id": document_id})
    assert response.status_code == 202, response.text
    status = wait_completed(client, document_id)
    assert status["status"] == "completed", status
    results = client.get(f"/api/documents/{document_id}/results").json()
    return document_id, status, results
