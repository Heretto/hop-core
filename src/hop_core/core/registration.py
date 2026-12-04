"""Who may create an account by signing up, rather than by invitation.

``REGISTRATION`` is ``open`` (anyone who can reach the app may sign up) or
``invite`` (accounts come from invitations). Left unset it is ``invite`` in
``SINGLE_ORG_MODE`` without ``ALLOWED_EMAIL_DOMAINS`` — there, signing up
makes you a member of the one organization, so an open sign-up is an open
door — and ``open`` everywhere else, where signing up only creates an
organization of your own.

Invite-only still lets a fresh deployment be set up: the first account (the
first member of the single organization, or the first user at all) may sign
up, and becomes the admin who invites everyone else. A single sign-on whose
verified email has a pending invitation is also let through, since that is
how invitees arrive under ``SSO_ONLY``.
"""

import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from hop_core.config import HopCoreSettings
from hop_core.models.organization import Organization, OrganizationMember
from hop_core.models.user import User

logger = logging.getLogger(__name__)

OPEN = "open"
INVITE = "invite"
REGISTRATION_MODES = (OPEN, INVITE)

INVITE_ONLY_DETAIL = (
    "Sign-up is by invitation only. If you were invited, use the link in your "
    "invitation email; otherwise ask an administrator to invite you."
)


def registration_mode(settings: HopCoreSettings) -> str:
    """The effective mode: the setting if given, else the safe default."""
    explicit = (settings.registration or "").strip().lower()
    if explicit:
        return explicit
    if settings.single_org_mode and not settings.allowed_domains_list:
        return INVITE
    return OPEN


def _is_first_account(db: Session, settings: HopCoreSettings) -> bool:
    if settings.single_org_mode:
        org = db.query(Organization).filter(Organization.slug == settings.single_org_slug).first()
        return org is None or db.query(OrganizationMember.id).filter(
            OrganizationMember.organization_id == org.id,
        ).first() is None
    return db.query(User.id).first() is None


def self_signup_allowed(db: Session, settings: HopCoreSettings) -> bool:
    """Whether someone uninvited may create an account right now."""
    return registration_mode(settings) == OPEN or _is_first_account(db, settings)


def require_self_signup_allowed(db: Session, settings: HopCoreSettings) -> None:
    """Refuse (403) an uninvited sign-up when registration is invite-only."""
    if not self_signup_allowed(db, settings):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=INVITE_ONLY_DETAIL)


def check_registration_setting(settings: HopCoreSettings) -> None:
    """Validate ``REGISTRATION`` at startup and say what it resolved to."""
    explicit = (settings.registration or "").strip().lower()
    if explicit and explicit not in REGISTRATION_MODES:
        raise RuntimeError(
            f"REGISTRATION must be one of {', '.join(REGISTRATION_MODES)}, not {settings.registration!r}."
        )
    if settings.single_org_mode and registration_mode(settings) == OPEN and not settings.allowed_domains_list:
        logger.warning(
            "REGISTRATION=open with SINGLE_ORG_MODE and no ALLOWED_EMAIL_DOMAINS: anyone who "
            "can reach this app can sign up and join organization %r as a member.",
            settings.single_org_slug,
        )
    elif settings.single_org_mode and not explicit and registration_mode(settings) == INVITE:
        logger.info(
            "SINGLE_ORG_MODE without ALLOWED_EMAIL_DOMAINS: sign-up is invitation-only "
            "(set REGISTRATION=open to change that)."
        )
