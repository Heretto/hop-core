"""SINGLE_ORG_MODE on a fresh database: the organization is created on first
sign-up and its first member becomes admin."""

import uuid

import pytest

from hop_core.config import configure, get_settings
from hop_core.core.single_org import _default_name
from hop_core.db import get_session_factory
from hop_core.models.enums import OrganizationRole
from hop_core.models.organization import Organization, OrganizationMember
from hop_core.models.user import User
from tests.conftest import _get_test_settings, login, make_email, register


@pytest.fixture
def slug(monkeypatch):
    """Turn single-org mode on with a slug no organization has yet, and sign-up
    open — these tests are about how sign-ups join; invite-only has its own."""
    value = f"acme-{uuid.uuid4().hex[:8]}"
    settings = get_settings()
    monkeypatch.setattr(settings, "single_org_mode", True)
    monkeypatch.setattr(settings, "single_org_slug", value)
    monkeypatch.setattr(settings, "registration", "open")
    return value


@pytest.fixture
def invite_only(slug, monkeypatch):
    """Single-org mode with REGISTRATION left unset — the default."""
    monkeypatch.setattr(get_settings(), "registration", None)
    return slug


@pytest.fixture
def db():
    session = get_session_factory()()
    yield session
    session.close()


def _orgs(db, slug):
    db.expire_all()
    return db.query(Organization).filter(Organization.slug == slug).all()


def _membership(db, email):
    db.expire_all()
    user = db.query(User).filter(User.email == email).one()
    members = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).all()
    return user, members


def _sso_sign_up(db, email):
    from hop_core.api.routes.sso import _handle_sso_login
    return _handle_sso_login(db, "google", f"google-{uuid.uuid4().hex}", email, "Someone")


class TestPasswordRegistration:
    def test_first_sign_up_creates_the_org_and_becomes_admin(self, client, db, slug):
        data = register(client)

        [org] = _orgs(db, slug)
        user, [member] = _membership(db, data["email"])
        assert member.organization_id == org.id
        assert member.role == OrganizationRole.ADMIN
        assert user.current_organization_id == org.id

    def test_later_sign_ups_join_the_same_org_as_members(self, client, db, slug):
        first = register(client)
        second = register(client)

        [org] = _orgs(db, slug)
        _, [first_member] = _membership(db, first["email"])
        _, [second_member] = _membership(db, second["email"])
        assert first_member.role == OrganizationRole.ADMIN
        assert second_member.role == OrganizationRole.MEMBER
        assert second_member.organization_id == org.id

    def test_no_personal_org_is_created(self, client, db, slug):
        data = register(client)
        _, members = _membership(db, data["email"])
        assert len(members) == 1

    def test_first_user_logs_in_as_admin_of_the_org(self, client, db, slug):
        data = register(client)
        resp = client.post("/api/v1/auth/login", json={"email": data["email"], "password": data["password"]})
        assert resp.status_code == 200, resp.text
        [org_info] = resp.json()["organizations"]
        assert org_info["slug"] == slug
        assert org_info["role"] == "admin"

    def test_name_comes_from_the_slug_by_default(self, client, db, slug):
        register(client)
        [org] = _orgs(db, slug)
        assert org.name == _default_name(slug)

    def test_single_org_name_is_used_when_set(self, client, db, slug, monkeypatch):
        monkeypatch.setattr(get_settings(), "single_org_name", "Acme Corporation")
        register(client)
        [org] = _orgs(db, slug)
        assert org.name == "Acme Corporation"


class TestExistingOrganization:
    def test_existing_org_is_reused_and_keeps_its_name(self, client, db, slug):
        db.add(Organization(id=uuid.uuid4(), name="Hand Made", slug=slug))
        db.commit()
        register(client)
        [org] = _orgs(db, slug)
        assert org.name == "Hand Made"

    def test_first_joiner_of_an_empty_existing_org_becomes_admin(self, client, db, slug):
        db.add(Organization(id=uuid.uuid4(), name="Hand Made", slug=slug))
        db.commit()
        data = register(client)
        _, [member] = _membership(db, data["email"])
        assert member.role == OrganizationRole.ADMIN


class TestSsoSignUp:
    def test_first_sso_sign_up_creates_the_org_and_becomes_admin(self, db, slug):
        email = make_email()
        user = _sso_sign_up(db, email)

        [org] = _orgs(db, slug)
        _, [member] = _membership(db, email)
        assert user.current_organization_id == org.id
        assert member.role == OrganizationRole.ADMIN

    def test_password_and_sso_sign_ups_share_the_org(self, client, db, slug):
        first = register(client)
        email = make_email()
        _sso_sign_up(db, email)

        [org] = _orgs(db, slug)
        _, [member] = _membership(db, email)
        assert member.organization_id == org.id
        assert member.role == OrganizationRole.MEMBER


class TestModeOff:
    def test_each_sign_up_gets_its_own_org(self, client, db):
        a, b = register(client), register(client)
        _, [ma] = _membership(db, a["email"])
        _, [mb] = _membership(db, b["email"])
        assert ma.organization_id != mb.organization_id
        assert ma.role == mb.role == OrganizationRole.ADMIN


class TestInviteOnlyByDefault:
    INVITE_ONLY = "Sign-up is by invitation only"

    def test_first_account_can_still_sign_up(self, client, db, invite_only):
        data = register(client)
        _, [member] = _membership(db, data["email"])
        assert member.role == OrganizationRole.ADMIN

    def test_later_sign_ups_are_refused(self, client, db, invite_only):
        register(client)
        email = make_email()
        resp = client.post("/api/v1/auth/register", json={"email": email, "password": "SecurePass123!"})

        assert resp.status_code == 403
        assert self.INVITE_ONLY in resp.json()["detail"]
        db.expire_all()
        assert db.query(User).filter(User.email == email).first() is None

    def test_an_existing_email_gets_the_same_answer(self, client, invite_only):
        """Invite-only doesn't reveal which addresses have accounts."""
        first = register(client)
        resp = client.post("/api/v1/auth/register",
                           json={"email": first["email"], "password": "SecurePass123!"})
        assert resp.status_code == 403
        assert self.INVITE_ONLY in resp.json()["detail"]

    def test_uninvited_sso_sign_up_is_refused(self, client, db, invite_only):
        from fastapi import HTTPException

        register(client)
        with pytest.raises(HTTPException) as caught:
            _sso_sign_up(db, make_email())
        assert caught.value.status_code == 403

    def test_invited_sso_sign_up_is_let_through(self, client, db, invite_only):
        admin = register(client)
        headers = {"Authorization": f"Bearer {login(client, admin['email'])}"}
        email = make_email()
        resp = client.post("/api/v1/organizations/invitations", headers=headers,
                           json={"email": email, "role": "member"})
        assert resp.status_code in (200, 201), resp.text

        _sso_sign_up(db, email)
        [org] = _orgs(db, invite_only)
        _, members = _membership(db, email)
        assert [m.organization_id for m in members] == [org.id]

    def test_existing_users_can_still_sign_in(self, client, invite_only):
        first = register(client)
        assert login(client, first["email"])

    def test_providers_report_whether_sign_up_is_offered(self, client, invite_only):
        assert client.get("/api/v1/auth/sso/providers").json()["self_registration"] is True
        register(client)
        assert client.get("/api/v1/auth/sso/providers").json()["self_registration"] is False

    def test_allowed_domains_keep_it_open(self, client, db, invite_only, monkeypatch):
        monkeypatch.setattr(get_settings(), "allowed_email_domains", "example.com")
        register(client)
        second = register(client)  # make_email() uses example.com
        _, [member] = _membership(db, second["email"])
        assert member.role == OrganizationRole.MEMBER

    def test_explicit_invite_applies_outside_single_org_mode(self, client, monkeypatch):
        register(client)  # so the next one is not the first account
        monkeypatch.setattr(get_settings(), "registration", "invite")
        resp = client.post("/api/v1/auth/register",
                           json={"email": make_email(), "password": "SecurePass123!"})
        assert resp.status_code == 403


class TestStartupGuard:
    def _create(self, **overrides):
        from hop_core.app_factory import create_hop_app
        settings = _get_test_settings().model_copy(update=overrides)
        try:
            return create_hop_app(settings_factory=lambda: settings)
        finally:
            # create_hop_app registers its factory globally; put the suite's back.
            configure(_get_test_settings)

    def test_mode_without_a_slug_refuses_to_start(self):
        with pytest.raises(RuntimeError, match="SINGLE_ORG_SLUG"):
            self._create(single_org_mode=True, single_org_slug=None)

    def test_blank_slug_refuses_to_start(self):
        with pytest.raises(RuntimeError, match="SINGLE_ORG_SLUG"):
            self._create(single_org_mode=True, single_org_slug="  ")

    def test_mode_with_a_slug_starts(self):
        assert self._create(single_org_mode=True, single_org_slug="acme") is not None

    def test_unknown_registration_mode_refuses_to_start(self):
        with pytest.raises(RuntimeError, match="REGISTRATION"):
            self._create(registration="closed")

    def test_open_single_org_warns(self, caplog):
        self._create(single_org_mode=True, single_org_slug="acme", registration="open")
        assert "anyone who can reach this app can sign up" in caplog.text


@pytest.mark.parametrize("slug,name", [
    ("acme", "Acme"),
    ("acme-corp", "Acme Corp"),
    ("acme_corp", "Acme Corp"),
    ("acme--corp-", "Acme Corp"),
])
def test_default_name(slug, name):
    assert _default_name(slug) == name


class TestConcurrentFirstSignUps:
    def test_losing_the_creation_race_reuses_the_winners_org(self, db, slug):
        """Another request creates the org between our lookup and our insert."""
        from hop_core.core.single_org import get_or_create_single_org

        winner = get_session_factory()()
        winner.add(Organization(id=uuid.uuid4(), name="Winner", slug=slug))
        winner.commit()
        winner.close()

        class StaleFirstLookup:
            """Session whose first lookup still sees no organization."""
            def __init__(self, session):
                self._session, self._stale = session, True

            def query(self, *args):
                q = self._session.query(*args)
                if self._stale:
                    self._stale = False
                    return type("Miss", (), {"filter": lambda *_: type("F", (), {"first": lambda *_: None})()})()
                return q

            def __getattr__(self, name):
                return getattr(self._session, name)

        org = get_or_create_single_org(StaleFirstLookup(db))
        assert org.name == "Winner"
        assert len(_orgs(db, slug)) == 1
