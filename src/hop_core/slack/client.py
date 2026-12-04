"""A small client for posting to Slack as a ``slack`` credential's bot.

Covers what apps built on hop-core have needed so far: posting a plain-text
message to a channel. Every message an exception carries is written for the
person who configured the connection, so a caller can show it as is.

Requests only ever go to ``https://slack.com/api/``, with a short timeout, and
redirects are never followed — a credential must not be able to point the
server anywhere but Slack.
"""

import re
from typing import Any, Dict, Optional

import httpx

from hop_core.core.security import decrypt_credentials

API_BASE = "https://slack.com/api"
REQUEST_TIMEOUT = 10.0  # seconds

#: Slack error codes, as readable sentences. Anything else is reported as
#: "Slack said: <code>."
ERROR_MESSAGES: Dict[str, str] = {
    "invalid_auth": "Slack didn't accept that token.",
    "not_authed": "Slack didn't accept that token.",
    "token_revoked": "That token has been revoked.",
    "account_inactive": "That token's app or account is inactive.",
    "channel_not_found": "Slack can't find that channel. Use its name or id, and invite the app to it.",
    "not_in_channel": "The app isn't in that channel. Invite it there (/invite @app).",
    "is_archived": "That channel is archived.",
    "missing_scope": "The token needs the chat:write scope.",
    "ratelimited": "Slack is rate limiting this app; try again shortly.",
}

CHANNEL_RE = re.compile(r"^(#?[a-z0-9][a-z0-9._-]{0,79}|[CGD][A-Z0-9]{6,20})$")


class SlackError(Exception):
    """A Slack request failed. The message is written for people."""


class SlackRateLimitError(SlackError):
    """Slack answered HTTP 429: the app is being rate limited."""


class SlackChannelError(ValueError):
    """A channel that is neither a channel name nor a channel id."""


def error_message(code: Optional[str]) -> str:
    """The readable message for a Slack error code."""
    return ERROR_MESSAGES.get(code or "", f"Slack said: {code or 'unknown_error'}.")


def escape(text: str) -> str:
    """Escape the three characters Slack's message markup gives meaning to.

    Run user-supplied text through this so it can't create mentions
    (``<!channel>``, ``<@U123>``) or links.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def clean_channel(channel: str) -> str:
    """A channel name (``#docs-feedback`` or ``docs-feedback``) or id
    (``C0123ABCD``), stripped of surrounding whitespace.

    Raises :class:`SlackChannelError` for anything else.
    """
    value = (channel or "").strip()
    if not CHANNEL_RE.match(value):
        raise SlackChannelError(
            "The channel is its name, such as #docs-feedback, or its id, such as C0123ABCD."
        )
    return value


def token_from_credential(credential: Any) -> str:
    """The bot token stored in a ``slack`` credential.

    ``credential`` is a :class:`hop_core.models.Credential` (anything with
    ``encrypted_data`` and ``name``). Raises :class:`SlackError` when it can't
    be decrypted or holds no token.
    """
    name = getattr(credential, "name", None) or "Slack"
    try:
        payload = decrypt_credentials(credential.encrypted_data)
    except Exception as exc:
        raise SlackError(
            f"The Slack connection {name!r} can't be decrypted: the server's "
            "ENCRYPTION_KEY has changed since it was saved. Re-enter it under Credentials."
        ) from exc

    token = str((payload or {}).get("bot_token") or "").strip()
    if not token:
        raise SlackError(
            f"The Slack connection {name!r} has no bot token. Add one under Credentials."
        )
    return token


def post_message(
    token: str,
    channel: str,
    text: str,
    *,
    transport: Optional[httpx.BaseTransport] = None,
) -> Dict[str, Any]:
    """Post ``text`` to ``channel`` as the token's bot; returns Slack's answer.

    Synchronous, so it can run from a background thread. ``transport`` is for
    tests. Raises :class:`SlackError` (or :class:`SlackRateLimitError`) with a
    message meant for people.
    """
    try:
        with httpx.Client(
            timeout=REQUEST_TIMEOUT, follow_redirects=False, transport=transport,
        ) as client:
            response = client.post(
                f"{API_BASE}/chat.postMessage",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=utf-8",
                },
                json={
                    "channel": channel,
                    "text": text,
                    "unfurl_links": False,
                    "unfurl_media": False,
                },
            )
    except httpx.HTTPError as exc:
        raise SlackError(f"Couldn't reach Slack ({type(exc).__name__}).") from exc

    if response.status_code == 429:
        raise SlackRateLimitError(ERROR_MESSAGES["ratelimited"])

    try:
        data = response.json()
    except ValueError as exc:
        raise SlackError(
            f"Slack's answer couldn't be read (HTTP {response.status_code})."
        ) from exc
    if not isinstance(data, dict):
        raise SlackError(f"Slack's answer couldn't be read (HTTP {response.status_code}).")

    if not data.get("ok"):
        code = data.get("error")
        if code == "ratelimited":
            raise SlackRateLimitError(error_message(code))
        raise SlackError(error_message(code))
    return data
