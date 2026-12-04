"""Settings are checked when the app is created (#7), and the API docs are
hidden in production (#10)."""

import pytest
from starlette.testclient import TestClient

from hop_core.config import configure
from hop_core.core.startup_checks import is_placeholder, settings_problems
from tests.conftest import _get_test_settings

STRONG_JWT = "Zq3v9N1kq0p8yT2wR7mX4cB6hJ5sL1dF0gK8eA3uV"
STRONG_APP = "pX7rT2mQ9wN4vB1kZ8yC3hL6sD0fG5jA2eU7iO4nR"
STRONG_ENC = "Wd8sK2pL5mN9qR3tV6xZ1bC4fH7jA0eG"
PRODUCTION = dict(app_env="production", jwt_secret_key=STRONG_JWT, app_secret_key=STRONG_APP,
                  encryption_key=STRONG_ENC, cookie_secure=True)


def settings(**overrides):
    return _get_test_settings().model_copy(update=overrides)


def create(**overrides):
    from hop_core.app_factory import create_hop_app
    s = settings(**overrides)
    try:
        return create_hop_app(settings_factory=lambda: s)
    finally:
        # create_hop_app registers its factory globally; put the suite's back.
        configure(_get_test_settings)


class TestPlaceholders:
    @pytest.mark.parametrize("value", [
        "CHANGE_ME", "change-me-in-production-please-0123456789", "your-secret-key",
        "replace_me", "secret", "dev", "", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "this-is-an-example-secret-value-0123456789",
    ])
    def test_placeholders(self, value):
        assert is_placeholder(value)

    def test_generated_value_is_not(self):
        assert not is_placeholder(STRONG_JWT)


class TestProduction:
    def test_strong_settings_start(self):
        assert create(**PRODUCTION) is not None

    @pytest.mark.parametrize("name", ["jwt_secret_key", "app_secret_key"])
    def test_placeholder_signing_secret_refuses_to_start(self, name):
        with pytest.raises(RuntimeError, match=name.upper()):
            create(**{**PRODUCTION, name: "change-me-to-a-long-random-string-please"})

    def test_short_signing_secret_refuses_to_start(self):
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY is 20 characters"):
            create(**{**PRODUCTION, "jwt_secret_key": "Zq3v9N1kq0p8yT2wR7mX"})

    def test_every_problem_is_reported_at_once(self):
        with pytest.raises(RuntimeError) as caught:
            create(**{**PRODUCTION, "jwt_secret_key": "CHANGE_ME", "app_secret_key": "CHANGE_ME"})
        assert "JWT_SECRET_KEY" in str(caught.value) and "APP_SECRET_KEY" in str(caught.value)

    def test_placeholder_encryption_key_only_warns(self, caplog):
        """Changing it would make stored credentials unreadable, so no forced change."""
        assert create(**{**PRODUCTION, "encryption_key": "CHANGE_ME_please_0123"}) is not None
        assert "ENCRYPTION_KEY is a placeholder" in caplog.text

    def test_short_encryption_key_refuses_to_start(self):
        with pytest.raises(RuntimeError, match="ENCRYPTION_KEY"):
            create(**{**PRODUCTION, "encryption_key": "short"})

    def test_insecure_cookies_warn(self, caplog):
        create(**{**PRODUCTION, "cookie_secure": False})
        assert "COOKIE_SECURE is false in production" in caplog.text

    def test_debug_warns(self, caplog):
        create(**{**PRODUCTION, "app_debug": True})
        assert "APP_DEBUG is on in production" in caplog.text


class TestDevelopment:
    def test_placeholders_only_warn(self):
        errors, warnings = settings_problems(settings(jwt_secret_key="CHANGE_ME"))
        assert errors == []
        assert any("JWT_SECRET_KEY" in w for w in warnings)

    def test_no_cookie_warning_outside_production(self):
        _, warnings = settings_problems(settings(jwt_secret_key=STRONG_JWT, app_secret_key=STRONG_APP))
        assert not any("COOKIE_SECURE" in w for w in warnings)

    def test_same_secret_twice_warns(self):
        _, warnings = settings_problems(settings(jwt_secret_key=STRONG_JWT, app_secret_key=STRONG_JWT))
        assert any("the same" in w for w in warnings)


class TestApiDocs:
    PATHS = ("/docs", "/redoc", "/openapi.json")

    def _statuses(self, **overrides):
        with TestClient(create(**overrides)) as client:
            return [client.get(path).status_code for path in self.PATHS]

    def test_hidden_in_production(self):
        assert self._statuses(**PRODUCTION) == [404, 404, 404]

    def test_shown_in_development(self, client):
        assert [client.get(path).status_code for path in self.PATHS] == [200, 200, 200]

    def test_production_can_opt_in(self):
        assert self._statuses(**PRODUCTION, enable_api_docs=True) == [200, 200, 200]

    def test_development_can_opt_out(self):
        assert self._statuses(enable_api_docs=False) == [404, 404, 404]
