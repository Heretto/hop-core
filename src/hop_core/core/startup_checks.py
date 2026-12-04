"""Settings checks that run once, when the app is created.

Most of what can go wrong with a deployment's secrets is silent: a JWT secret
copied from an example file still signs tokens, and anyone who has read that
file can sign them too. These checks make that loud. In production
(``APP_ENV=production``) a weak or placeholder signing secret stops the app
from starting; problems that would be more harmful to fix by force — the
encryption key, which every stored credential depends on — are warnings.
"""

import logging
import re
from typing import List

from hop_core.config import HopCoreSettings

logger = logging.getLogger(__name__)

#: Shortest signing secret accepted in production. 32 characters is what the
#: README asks for and what ``secrets.token_urlsafe(24)`` produces.
MIN_SIGNING_SECRET_LENGTH = 32
#: Matches what ``_get_fernet`` already enforces on first use.
MIN_ENCRYPTION_KEY_LENGTH = 16

_PLACEHOLDER = re.compile(
    r"change[-_ ]?me|replace[-_ ]?me|your[-_ ]|placeholder|example|secret[-_]?key[-_]?here"
    r"|^(secret|password|test|dev|development|default|xxx+)$",
    re.IGNORECASE,
)

GENERATE_HINT = (
    "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(32))\""
)


def is_placeholder(value: str) -> bool:
    """Whether a secret looks like one copied from an example, not generated."""
    value = (value or "").strip()
    return not value or bool(_PLACEHOLDER.search(value)) or len(set(value)) < 4


def is_production(settings: HopCoreSettings) -> bool:
    return (settings.app_env or "").strip().lower() == "production"


def settings_problems(settings: HopCoreSettings) -> "tuple[List[str], List[str]]":
    """``(errors, warnings)`` for these settings. Errors only in production."""
    errors: List[str] = []
    warnings: List[str] = []
    production = is_production(settings)

    for name, value in (("JWT_SECRET_KEY", settings.jwt_secret_key),
                        ("APP_SECRET_KEY", settings.app_secret_key)):
        if is_placeholder(value):
            problem = f"{name} is a placeholder, so anyone who has seen it can forge sessions."
        elif len(value) < MIN_SIGNING_SECRET_LENGTH:
            problem = (f"{name} is {len(value)} characters; use at least "
                       f"{MIN_SIGNING_SECRET_LENGTH}.")
        else:
            continue
        (errors if production else warnings).append(f"{problem} {GENERATE_HINT}")

    if settings.jwt_secret_key and settings.jwt_secret_key == settings.app_secret_key:
        warnings.append("JWT_SECRET_KEY and APP_SECRET_KEY are the same; give each its own value.")

    # Changing the encryption key makes every stored credential unreadable, so
    # a weak one is reported, never refused: the fix is a planned re-entry of
    # credentials, not a deployment that won't start.
    key = settings.encryption_key or ""
    if len(key) < MIN_ENCRYPTION_KEY_LENGTH:
        errors.append(f"ENCRYPTION_KEY must be at least {MIN_ENCRYPTION_KEY_LENGTH} characters. "
                      f"{GENERATE_HINT}")
    elif is_placeholder(key):
        warnings.append(
            "ENCRYPTION_KEY is a placeholder. Changing it makes stored credentials unreadable, "
            "so plan to re-enter them under Credentials after setting a generated key."
        )

    if production:
        if not settings.cookie_secure:
            warnings.append(
                "COOKIE_SECURE is false in production: auth cookies are also sent over plain "
                "HTTP, and HSTS is off. Set COOKIE_SECURE=true (AGENTS.md §13)."
            )
        if settings.app_debug:
            warnings.append("APP_DEBUG is on in production: SQL and debug logging is enabled.")

    return errors, warnings


def check_settings(settings: HopCoreSettings) -> None:
    """Log every warning, then refuse to start if anything is an error."""
    errors, warnings = settings_problems(settings)
    for message in warnings:
        logger.warning(message)
    if errors:
        raise RuntimeError("Refusing to start:\n- " + "\n- ".join(errors))
