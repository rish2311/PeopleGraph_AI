from fastapi.testclient import TestClient
from app.main import app

# API startup does not connect until a DB-backed endpoint is used.
def test_openapi_available():
    response = TestClient(app).get('/openapi.json')
    assert response.status_code == 200
    paths = response.json()['paths']
    assert '/api/v1/people' in paths
    assert '/api/v1/crustdata/search' in paths
    assert '/api/v1/auth/register' in paths
    assert '/api/v1/auth/login' in paths
