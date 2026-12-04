"""Posting to Slack through a ``slack`` credential.

``token_from_credential`` reads the bot token out of a stored credential;
``post_message`` posts to a channel as that bot. ``clean_channel`` validates a
channel a user typed, and ``escape`` makes user-supplied text safe to post.
"""

from hop_core.slack.client import (
    ERROR_MESSAGES,
    SlackChannelError,
    SlackError,
    SlackRateLimitError,
    clean_channel,
    error_message,
    escape,
    post_message,
    token_from_credential,
)

__all__ = [
    "ERROR_MESSAGES",
    "SlackChannelError",
    "SlackError",
    "SlackRateLimitError",
    "clean_channel",
    "error_message",
    "escape",
    "post_message",
    "token_from_credential",
]
