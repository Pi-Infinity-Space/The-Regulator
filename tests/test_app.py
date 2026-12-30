from fastapi.testclient import TestClient

from sidecar.app import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_presets():
    response = client.get("/v1/presets")
    assert response.status_code == 200
    assert "frugal" in response.json()


def test_hard_cap_header():
    response = client.post(
        "/v1/chat/completions",
        headers={"x-regulator-tenant": "cap-test", "x-regulator-preset": "frugal"},
        json={"model": "gpt-4o-mini", "messages": []},
    )
    assert response.status_code in (402, 502)


def test_model_registry_is_visible():
    response = client.get("/v1/models")
    assert response.status_code == 200
    models = response.json()["providers"]
    assert any(model["model"] == "gpt-4o-mini" for model in models)
