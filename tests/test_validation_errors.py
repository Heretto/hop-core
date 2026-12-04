"""A 422 never echoes what was submitted."""

from hop_core.core.validation_errors import safe_validation_errors
from tests.conftest import register, login, auth_headers

SECRET = "sk-live-do-not-echo-0123456789"


def test_credential_body_with_a_wrong_key_does_not_echo_the_token(client):
    user = register(client)
    headers = auth_headers(login(client, user["email"]))

    resp = client.post("/api/v1/credentials", headers=headers, json={
        "type": "jira", "name": "Jira", "data": {"api_token": SECRET},
    })

    assert resp.status_code == 422
    assert SECRET not in resp.text
    (error,) = [e for e in resp.json()["detail"] if e["loc"][-1] == "credentials"]
    assert set(error) == {"type", "loc", "msg"}
    assert error["type"] == "missing"


def test_register_with_a_short_password_does_not_echo_it(client):
    resp = client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "hunter2"})

    assert resp.status_code == 422
    assert "hunter2" not in resp.text
    assert resp.json()["detail"][0]["loc"] == ["body", "password"]


def test_malformed_json_does_not_echo_the_body(client):
    resp = client.post("/api/v1/auth/login", content=f'{{"password": "{SECRET}"',
                       headers={"Content-Type": "application/json"})

    assert resp.status_code == 422
    assert SECRET not in resp.text


def test_only_type_loc_and_msg_survive():
    errors = [{
        "type": "string_too_short", "loc": ("body", "password"), "msg": "too short",
        "input": SECRET, "ctx": {"min_length": 8}, "url": "https://errors.pydantic.dev",
    }]
    assert safe_validation_errors(errors) == [
        {"type": "string_too_short", "loc": ("body", "password"), "msg": "too short"},
    ]
