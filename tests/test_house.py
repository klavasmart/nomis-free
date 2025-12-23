from starlette.testclient import TestClient


def test_house_endpoint_returns_phase(engine, handle, fastapi_app):
    for _ in engine.stream_turn(handle, "привет"):
        pass
    client = TestClient(fastapi_app)
    response = client.get("/api/nomis/house")
    assert response.status_code == 200
    payload = response.json()
    assert "phase" in payload
    assert "climate_tail" in payload
