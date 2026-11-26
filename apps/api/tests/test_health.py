from fastapi.testclient import TestClient
from app.main import app

# API startup does not connect until a DB-backed endpoint is used.
def test_openapi_available():
    response = TestClient(app).get('/openapi.json')
    assert response.status_code == 200
    assert '/api/v1/people' in response.json()['paths']
