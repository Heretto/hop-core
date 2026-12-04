"""Tests for /api/v1/credentials/* endpoints."""

import uuid
import pytest
from tests.conftest import register, login, auth_headers, make_email


@pytest.fixture
def user_with_cred(client, new_user):
    """User who already has one credential in their org."""
    resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
        "type": "api_key",
        "name": "My Test Credential",
        "credentials": {"api_key": "sk-test-1234567890abcdef"},
    })
    assert resp.status_code == 200, resp.text
    return {**new_user, "credential": resp.json()}


class TestListCredentials:
    def test_returns_list(self, client, new_user):
        resp = client.get("/api/v1/credentials", headers=new_user["headers"])
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_created_credentials_appear(self, client, user_with_cred):
        resp = client.get("/api/v1/credentials", headers=user_with_cred["headers"])
        assert resp.status_code == 200
        cred_ids = [c["id"] for c in resp.json()]
        assert user_with_cred["credential"]["id"] in cred_ids

    def test_unauthenticated_rejected(self, client):
        resp = client.get("/api/v1/credentials")
        assert resp.status_code == 401


class TestCreateCredential:
    def test_creates_with_metadata(self, client, new_user):
        cred_name = f"OpenAI Key {make_email()[:6]}"
        resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
            "type": "openai",
            "name": cred_name,
            "credentials": {"api_key": "sk-test-abc123"},
        })
        assert resp.status_code == 200
        body = resp.json()
        assert "id" in body
        assert body["type"] == "openai"
        assert body["name"] == cred_name
        assert "created_at" in body

    def test_does_not_return_raw_secrets(self, client, new_user):
        resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
            "type": "secret_check",
            "name": f"Secret Check {make_email()[:6]}",
            "credentials": {"api_key": "super-secret-value"},
        })
        assert resp.status_code == 200
        body = resp.json()
        # The raw credentials dict should not appear in the response
        assert "credentials" not in body or "super-secret-value" not in str(body)

    def test_duplicate_name_and_type_rejected(self, client, user_with_cred):
        resp = client.post("/api/v1/credentials", headers=user_with_cred["headers"], json={
            "type": "api_key",
            "name": "My Test Credential",
            "credentials": {"api_key": "different-key"},
        })
        assert resp.status_code == 400

    def test_same_name_different_type_allowed(self, client, user_with_cred):
        resp = client.post("/api/v1/credentials", headers=user_with_cred["headers"], json={
            "type": "openai",
            "name": "My Test Credential",
            "credentials": {"api_key": "sk-openai-key"},
        })
        assert resp.status_code == 200

    def test_unauthenticated_rejected(self, client):
        resp = client.post("/api/v1/credentials", json={
            "type": "api_key", "name": "Test", "credentials": {},
        })
        assert resp.status_code == 401


class TestGetCredential:
    def test_get_by_id(self, client, user_with_cred):
        cred_id = user_with_cred["credential"]["id"]
        resp = client.get(f"/api/v1/credentials/{cred_id}", headers=user_with_cred["headers"])
        assert resp.status_code == 200
        assert resp.json()["id"] == cred_id

    def test_nonexistent_returns_404(self, client, new_user):
        resp = client.get(f"/api/v1/credentials/{uuid.uuid4()}", headers=new_user["headers"])
        assert resp.status_code == 404

    def test_other_orgs_credential_not_accessible(self, client, user_with_cred):
        other = register(client)
        other_token = login(client, other["email"], other["password"])
        other_headers = auth_headers(other_token)

        cred_id = user_with_cred["credential"]["id"]
        resp = client.get(f"/api/v1/credentials/{cred_id}", headers=other_headers)
        assert resp.status_code == 404


class TestUpdateCredential:
    def test_rename(self, client, user_with_cred):
        cred_id = user_with_cred["credential"]["id"]
        new_name = f"Renamed Cred {make_email()[:6]}"
        resp = client.put(f"/api/v1/credentials/{cred_id}", headers=user_with_cred["headers"],
                          json={"name": new_name})
        assert resp.status_code == 200
        assert resp.json()["name"] == new_name

    def test_update_credentials_data(self, client, user_with_cred):
        cred_id = user_with_cred["credential"]["id"]
        resp = client.put(f"/api/v1/credentials/{cred_id}", headers=user_with_cred["headers"],
                          json={"credentials": {"api_key": "sk-updated-key-xyz"}})
        assert resp.status_code == 200

    def test_nonexistent_returns_404(self, client, new_user):
        resp = client.put(f"/api/v1/credentials/{uuid.uuid4()}", headers=new_user["headers"],
                          json={"name": "Updated"})
        assert resp.status_code == 404


class TestDeleteCredential:
    def test_delete_removes_credential(self, client, new_user):
        create_resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
            "type": "delete_test",
            "name": f"Delete Me {make_email()[:6]}",
            "credentials": {"token": "abc"},
        })
        cred_id = create_resp.json()["id"]

        del_resp = client.delete(f"/api/v1/credentials/{cred_id}", headers=new_user["headers"])
        assert del_resp.status_code == 200

        get_resp = client.get(f"/api/v1/credentials/{cred_id}", headers=new_user["headers"])
        assert get_resp.status_code == 404

    def test_nonexistent_returns_404(self, client, new_user):
        resp = client.delete(f"/api/v1/credentials/{uuid.uuid4()}", headers=new_user["headers"])
        assert resp.status_code == 404


# ── Who may change credentials (members read and test; admins write) ─────────

from hop_core.core.security import create_access_token, decrypt_credentials
from hop_core.credentials import AI_PROVIDER_TYPES, CredentialTesterRegistry, register_builtin_types
from hop_core.db import get_session_factory
from hop_core.models.credential import Credential
from hop_core.models.enums import CredentialTypeRegistry, OrganizationRole
from hop_core.models.organization import OrganizationMember
from hop_core.models.user import User
from tests.conftest import auth_headers, login, register

HERETTO = {"server_url": "https://acme.heretto.com", "username": "me",
           "token": "heretto-secret-token"}


@pytest.fixture
def builtin_types():
    CredentialTypeRegistry.clear()
    CredentialTesterRegistry.clear()
    register_builtin_types("jira", "heretto", *AI_PROVIDER_TYPES)
    yield
    CredentialTypeRegistry.clear()
    CredentialTesterRegistry.clear()


def _org_id_of(email):
    db = get_session_factory()()
    try:
        return db.query(User).filter(User.email == email).one().current_organization_id
    finally:
        db.close()


def _join(client, org_id, role=OrganizationRole.MEMBER):
    """A new user who belongs to ``org_id`` with ``role``; returns auth headers."""
    data = register(client)
    db = get_session_factory()()
    try:
        user = db.query(User).filter(User.email == data["email"]).one()
        db.add(OrganizationMember(user_id=user.id, organization_id=org_id, role=role))
        user.current_organization_id = org_id
        db.commit()
        token = create_access_token(data={
            "sub": str(user.id), "email": user.email,
            "org_id": str(org_id), "org_role": role.value,
        })
    finally:
        db.close()
    return auth_headers(token)



@pytest.fixture
def org(client, builtin_types):
    """An admin, a member of the same org, and a Heretto credential."""
    admin = register(client)
    admin_headers = auth_headers(login(client, admin["email"]))
    resp = client.post("/api/v1/credentials", headers=admin_headers, json={
        "type": "heretto", "name": f"Heretto {uuid.uuid4().hex[:6]}", "credentials": HERETTO,
    })
    assert resp.status_code == 200, resp.text
    org_id = _org_id_of(admin["email"])
    return {
        "admin": admin_headers,
        "member": _join(client, org_id),
        "credential_id": resp.json()["id"],
    }


def _stored(credential_id):
    db = get_session_factory()()
    try:
        cred = db.query(Credential).filter(Credential.id == uuid.UUID(credential_id)).one()
        return decrypt_credentials(cred.encrypted_data)
    finally:
        db.close()


class TestMembersCannotWrite:
    def test_member_can_list_and_read(self, client, org):
        assert client.get("/api/v1/credentials", headers=org["member"]).status_code == 200
        resp = client.get(f"/api/v1/credentials/{org['credential_id']}", headers=org["member"])
        assert resp.status_code == 200
        assert "heretto-secret-token" not in resp.text

    def test_member_cannot_create(self, client, org):
        resp = client.post("/api/v1/credentials", headers=org["member"], json={
            "type": "heretto", "name": "Mine", "credentials": HERETTO,
        })
        assert resp.status_code == 403

    def test_member_cannot_repoint_a_credential(self, client, org):
        """The exfiltration path: new server_url, token left blank."""
        resp = client.put(f"/api/v1/credentials/{org['credential_id']}", headers=org["member"],
                          json={"credentials": {"server_url": "https://attacker.example", "token": ""}})
        assert resp.status_code == 403
        assert _stored(org["credential_id"])["server_url"] == "https://acme.heretto.com"

    def test_member_cannot_rename(self, client, org):
        resp = client.put(f"/api/v1/credentials/{org['credential_id']}", headers=org["member"],
                          json={"name": "Renamed"})
        assert resp.status_code == 403

    def test_member_cannot_delete(self, client, org):
        resp = client.delete(f"/api/v1/credentials/{org['credential_id']}", headers=org["member"])
        assert resp.status_code == 403
        assert client.get(f"/api/v1/credentials/{org['credential_id']}",
                          headers=org["admin"]).status_code == 200

    def test_member_can_still_test(self, client, org, monkeypatch):
        from hop_core.credentials import CredentialTestResult

        async def ok(payload):
            return CredentialTestResult(success=True, message="ok")

        CredentialTesterRegistry.register("heretto", ok)
        resp = client.post(f"/api/v1/credentials/{org['credential_id']}/test", headers=org["member"])
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_removed_member_sees_nothing(self, client, org):
        """A token naming an org the user has since left grants nothing."""
        db = get_session_factory()()
        try:
            from hop_core.core.security import decode_token
            user_id = decode_token(org["member"]["Authorization"].split()[1])["sub"]
            db.query(OrganizationMember).filter(
                OrganizationMember.user_id == uuid.UUID(user_id)).delete()
            db.commit()
        finally:
            db.close()

        assert client.get("/api/v1/credentials", headers=org["member"]).json() == []
        assert client.get(f"/api/v1/credentials/{org['credential_id']}",
                          headers=org["member"]).status_code == 404

    def test_second_admin_can_write(self, client, org):
        org_id = _org_id_of_credential(org["credential_id"])
        other_admin = _join(client, org_id, OrganizationRole.ADMIN)
        resp = client.put(f"/api/v1/credentials/{org['credential_id']}", headers=other_admin,
                          json={"name": "Renamed by admin"})
        assert resp.status_code == 200


def _org_id_of_credential(credential_id):
    db = get_session_factory()()
    try:
        return db.query(Credential).filter(
            Credential.id == uuid.UUID(credential_id)).one().organization_id
    finally:
        db.close()


class TestNewDestinationNeedsSecrets:
    def _put(self, client, org, credentials):
        return client.put(f"/api/v1/credentials/{org['credential_id']}",
                          headers=org["admin"], json={"credentials": credentials})

    @pytest.mark.parametrize("credentials", [
        {"server_url": "https://other.heretto.com", "token": ""},
        {"server_url": "https://other.heretto.com"},
        {"server_url": "https://other.heretto.com", "token": "   "},
    ])
    def test_changed_url_without_the_secret_is_refused(self, client, org, credentials):
        resp = self._put(client, org, credentials)

        assert resp.status_code == 400
        assert "Server URL" in resp.json()["detail"]
        assert "API Token" in resp.json()["detail"]
        assert _stored(org["credential_id"]) == HERETTO

    def test_changed_url_with_the_secret_is_saved(self, client, org):
        resp = self._put(client, org, {"server_url": "https://other.heretto.com",
                                       "token": "a-new-token-value"})

        assert resp.status_code == 200
        stored = _stored(org["credential_id"])
        assert stored["server_url"] == "https://other.heretto.com"
        assert stored["token"] == "a-new-token-value"

    def test_unchanged_url_keeps_the_blank_secret_rule(self, client, org):
        resp = self._put(client, org, {"server_url": "https://acme.heretto.com ",
                                       "username": "someone-else", "token": ""})

        assert resp.status_code == 200
        stored = _stored(org["credential_id"])
        assert stored["token"] == "heretto-secret-token"
        assert stored["username"] == "someone-else"

    def test_unregistered_type_needs_every_stored_field(self, client, new_user):
        resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
            "type": "custom", "name": "Custom",
            "credentials": {"server_url": "https://a.example.com", "secret": "s3cret-value"},
        })
        cred_id = resp.json()["id"]

        resp = client.put(f"/api/v1/credentials/{cred_id}", headers=new_user["headers"],
                          json={"credentials": {"server_url": "https://b.example.com"}})
        assert resp.status_code == 400
        assert "secret" in resp.json()["detail"]

        resp = client.put(f"/api/v1/credentials/{cred_id}", headers=new_user["headers"],
                          json={"credentials": {"server_url": "https://b.example.com",
                                                "secret": "s3cret-value"}})
        assert resp.status_code == 200


class TestDestinationsCheckedOnSave:
    """An internal address is refused when saved, not only when used."""

    @pytest.mark.parametrize("url", [
        "https://127.0.0.1", "https://169.254.169.254/latest", "https://10.0.0.5",
        "https://[::1]:8443", "ftp://acme.heretto.com", "https://",
    ])
    def test_create_refuses(self, client, org, url):
        resp = client.post("/api/v1/credentials", headers=org["admin"], json={
            "type": "heretto", "name": f"Bad {uuid.uuid4().hex[:6]}",
            "credentials": {**HERETTO, "server_url": url},
        })
        assert resp.status_code == 400
        assert resp.json()["detail"].startswith("Server URL: ")

    def test_update_refuses(self, client, org):
        resp = client.put(f"/api/v1/credentials/{org['credential_id']}", headers=org["admin"],
                          json={"credentials": {"server_url": "https://169.254.169.254",
                                                "token": "a-new-token-value"}})
        assert resp.status_code == 400
        assert _stored(org["credential_id"]) == HERETTO

    def test_unregistered_type_server_url_is_checked(self, client, new_user):
        resp = client.post("/api/v1/credentials", headers=new_user["headers"], json={
            "type": "custom", "name": "Custom", "credentials": {"server_url": "https://127.0.0.1"},
        })
        assert resp.status_code == 400

    def test_unresolvable_host_is_saved(self, client, org):
        """DNS trouble at save time isn't a reason to refuse; use is checked again."""
        resp = client.post("/api/v1/credentials", headers=org["admin"], json={
            "type": "heretto", "name": f"Later {uuid.uuid4().hex[:6]}",
            "credentials": {**HERETTO, "server_url": "https://not-yet.invalid"},
        })
        assert resp.status_code == 200

    def test_a_stored_value_does_not_block_a_rename(self, client, org):
        db = get_session_factory()()
        try:
            from hop_core.core.security import encrypt_credentials
            cred = db.query(Credential).filter(
                Credential.id == uuid.UUID(org["credential_id"])).one()
            cred.encrypted_data = encrypt_credentials({**HERETTO, "server_url": "https://10.0.0.5"})
            db.commit()
        finally:
            db.close()

        resp = client.put(f"/api/v1/credentials/{org['credential_id']}", headers=org["admin"],
                          json={"name": "Renamed", "credentials": {"server_url": "https://10.0.0.5"}})
        assert resp.status_code == 200
