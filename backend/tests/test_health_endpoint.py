from fastapi.testclient import TestClient

from app.main import app


def test_health_is_public_liveness_without_dependency_details():
    response=TestClient(app).get('/health')
    assert response.status_code==200
    assert response.json()=={'status':'ok','service':'dms-ai-platform-api'}
    assert '/health' not in app.openapi()['paths']
