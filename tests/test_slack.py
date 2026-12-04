"""Tests for the built-in Slack credential type, its tester, and the client."""

import json
from types import SimpleNamespace

import httpx
import pytest

from hop_core.core.security import encrypt_credentials
from hop_core.credentials import (
    CredentialTesterRegistry,
    get_spec,
    register_builtin_types,
    run_test,
)
from hop_core.credentials import testers
from hop_core.models.enums import CredentialTypeRegistry
from hop_core.slack import (
    ERROR_MESSAGES,
    SlackChannelError,
    SlackError,
    SlackRateLimitError,
    clean_channel,
    escape,
    post_message,
    token_from_credential,
)
from tests.test_credential_testing import FakeResponse, fake_http  # noqa: F401

TOKEN = "xoxb-1234567890-secret-token"


@pytest.fixture(autouse=True)
def _registered_types():
    CredentialTypeRegistry.clear()
    CredentialTesterRegistry.clear()
    register_builtin_types("slack")
    yield
    CredentialTypeRegistry.clear()
    CredentialTesterRegistry.clear()


# ── Registration ──────────────────────────────────────────────────────────────

class TestRegistration:
    def test_the_type_exists(self):
        spec = get_spec("slack")
        assert spec is not None
        assert spec.label == "Slack"
        assert spec.icon == "forum"
        assert spec.description == "A Slack app's bot token, to post messages to a channel."
        assert spec.is_ai_configuration is False

    def test_bot_token_is_its_only_field_and_is_secret(self):
        (field,) = get_spec("slack").fields
        assert field.name == "bot_token"
        assert field.type == "password"
        assert field.secret is True
        assert field.placeholder == "xoxb-..."
        assert "chat:write" in field.help
        assert "https://api.slack.com/authentication/token-types#bot" in field.help

    def test_the_tester_is_registered(self):
        assert CredentialTesterRegistry.is_testable("slack")
        assert get_spec("slack").testable is True


# ── Tester ────────────────────────────────────────────────────────────────────

class TestSlackTester:
    async def test_success_names_workspace_and_user(self, fake_http):
        fake_http(FakeResponse(200, {"ok": True, "team": "Acme", "user": "feedback-bot"}))

        result = await run_test("slack", {"bot_token": TOKEN})

        assert result.success is True
        assert result.message == "Connected to Slack workspace Acme as feedback-bot."

    async def test_posts_bearer_token_to_auth_test(self, fake_http):
        client = fake_http(FakeResponse(200, {"ok": True, "team": "Acme", "user": "bot"}))

        await testers.test_slack({"bot_token": TOKEN})

        request = client.requests[0]
        assert request["method"] == "POST"
        assert request["url"] == "https://slack.com/api/auth.test"
        assert request["headers"]["Authorization"] == f"Bearer {TOKEN}"

    @pytest.mark.parametrize("payload", [{}, {"bot_token": "  "}])
    async def test_missing_token(self, fake_http, payload):
        client = fake_http()

        result = await run_test("slack", payload)

        assert result.success is False
        assert result.message == "Missing required field(s): bot_token"
        assert client.requests == []

    async def test_network_error(self, monkeypatch):
        class Unreachable:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def post(self, url, **kwargs):
                raise httpx.ConnectError("boom")

        monkeypatch.setattr(testers, "_client", lambda **kwargs: Unreachable())

        result = await run_test("slack", {"bot_token": TOKEN})

        assert result.success is False
        assert result.message == "Couldn't reach Slack."

    async def test_unparseable_body(self, fake_http):
        class NotJson(FakeResponse):
            def json(self):
                raise json.JSONDecodeError("bad", "<html>", 0)

        fake_http(NotJson(502, text="<html>Bad gateway</html>"))

        result = await run_test("slack", {"bot_token": TOKEN})

        assert result.success is False
        assert result.message == "Couldn't reach Slack."
        assert result.exchange is not None

    @pytest.mark.parametrize("code", sorted(ERROR_MESSAGES))
    async def test_mapped_error_codes(self, fake_http, code):
        fake_http(FakeResponse(200, {"ok": False, "error": code}))

        result = await run_test("slack", {"bot_token": TOKEN})

        assert result.success is False
        assert result.message == ERROR_MESSAGES[code]

    async def test_unmapped_error_code(self, fake_http):
        fake_http(FakeResponse(200, {"ok": False, "error": "team_added_to_org"}))

        result = await run_test("slack", {"bot_token": TOKEN})

        assert result.message == "Slack said: team_added_to_org."


# ── post_message ──────────────────────────────────────────────────────────────

def transport_answering(*, status=200, body=None, content=None, raises=None):
    """A MockTransport that records requests and gives one canned answer."""
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if raises is not None:
            raise raises
        if content is not None:
            return httpx.Response(status, content=content)
        return httpx.Response(status, json=body if body is not None else {"ok": True})

    return httpx.MockTransport(handler), seen


class TestPostMessage:
    def test_request(self):
        transport, seen = transport_answering(body={"ok": True, "ts": "1.2"})

        answer = post_message(TOKEN, "#docs-feedback", "Hello", transport=transport)

        assert answer["ts"] == "1.2"
        (request,) = seen
        assert request.method == "POST"
        assert str(request.url) == "https://slack.com/api/chat.postMessage"
        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        assert json.loads(request.content) == {
            "channel": "#docs-feedback",
            "text": "Hello",
            "unfurl_links": False,
            "unfurl_media": False,
        }

    def test_redirects_are_not_followed(self):
        """A credential must not be able to send the server anywhere but Slack."""
        seen = []

        def redirecting(request):
            seen.append(str(request.url))
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/"})

        with pytest.raises(SlackError, match="couldn't be read"):
            post_message(TOKEN, "C0123ABCD", "Hi", transport=httpx.MockTransport(redirecting))
        assert seen == ["https://slack.com/api/chat.postMessage"]

    def test_uses_a_ten_second_timeout(self, monkeypatch):
        captured = {}
        real_client = httpx.Client

        def spy(**kwargs):
            captured.update(kwargs)
            return real_client(**kwargs)

        monkeypatch.setattr("hop_core.slack.client.httpx.Client", spy)
        transport, _ = transport_answering()

        post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)

        assert captured["timeout"] == 10.0
        assert captured["follow_redirects"] is False

    def test_429_is_a_rate_limit_error(self):
        transport, _ = transport_answering(status=429, body={"ok": False, "error": "ratelimited"})

        with pytest.raises(SlackRateLimitError) as caught:
            post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)
        assert isinstance(caught.value, SlackError)
        assert str(caught.value) == ERROR_MESSAGES["ratelimited"]

    def test_unreadable_body(self):
        transport, _ = transport_answering(content=b"<html>oops</html>")

        with pytest.raises(SlackError, match="couldn't be read"):
            post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)

    @pytest.mark.parametrize("code", sorted(ERROR_MESSAGES))
    def test_ok_false_raises_the_mapped_message(self, code):
        transport, _ = transport_answering(body={"ok": False, "error": code})

        with pytest.raises(SlackError) as caught:
            post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)
        assert str(caught.value) == ERROR_MESSAGES[code]

    def test_ok_false_with_an_unmapped_code(self):
        transport, _ = transport_answering(body={"ok": False, "error": "msg_too_long"})

        with pytest.raises(SlackError, match=r"^Slack said: msg_too_long\.$"):
            post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)

    @pytest.mark.parametrize("exc", [
        httpx.ConnectError("refused"),
        httpx.ReadTimeout("slow"),
    ])
    def test_network_errors(self, exc):
        transport, _ = transport_answering(raises=exc)

        with pytest.raises(SlackError) as caught:
            post_message(TOKEN, "C0123ABCD", "Hi", transport=transport)
        assert str(caught.value) == f"Couldn't reach Slack ({type(exc).__name__})."


# ── token_from_credential ─────────────────────────────────────────────────────

def credential(payload=None, *, encrypted_data=None, name="Docs feedback"):
    data = encrypted_data if encrypted_data is not None else encrypt_credentials(payload)
    return SimpleNamespace(name=name, encrypted_data=data)


class TestTokenFromCredential:
    def test_good_token(self):
        assert token_from_credential(credential({"bot_token": f"  {TOKEN} "})) == TOKEN

    @pytest.mark.parametrize("payload", [{}, {"bot_token": ""}, {"bot_token": "   "}])
    def test_blank_token_names_the_credential(self, payload):
        with pytest.raises(SlackError, match="Docs feedback"):
            token_from_credential(credential(payload))

    def test_undecryptable_credential(self):
        with pytest.raises(SlackError) as caught:
            token_from_credential(credential(encrypted_data=b"not-a-fernet-token"))
        message = str(caught.value)
        assert "ENCRYPTION_KEY" in message
        assert "Credentials" in message


# ── escape and clean_channel ──────────────────────────────────────────────────

class TestEscape:
    def test_escapes_markup(self):
        assert escape("<!channel> & <@U123|bob> > hi") == (
            "&lt;!channel&gt; &amp; &lt;@U123|bob&gt; &gt; hi"
        )

    def test_ampersand_first_so_nothing_is_double_escaped(self):
        assert escape("&lt;") == "&amp;lt;"

    def test_plain_text_unchanged(self):
        assert escape("Great page, thanks!") == "Great page, thanks!"


class TestCleanChannel:
    @pytest.mark.parametrize("channel", [
        "#docs-feedback", "docs-feedback", "docs.feedback_2", "C0123ABCD",
        "G0123ABCD", "D0123ABCD", " #docs-feedback ",
    ])
    def test_valid(self, channel):
        assert clean_channel(channel) == channel.strip()

    @pytest.mark.parametrize("channel", [
        "", "   ", "#", "Docs-Feedback", "#-docs", "docs feedback", "docs/feedback",
        "<!channel>", "https://evil.example", "X0123ABCD", "C01", "#" + "a" * 81,
    ])
    def test_invalid(self, channel):
        with pytest.raises(SlackChannelError) as caught:
            clean_channel(channel)
        assert isinstance(caught.value, ValueError)
        assert str(caught.value) == (
            "The channel is its name, such as #docs-feedback, or its id, such as C0123ABCD."
        )
