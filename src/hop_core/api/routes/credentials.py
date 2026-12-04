"""Generic credential CRUD routes.

Credentials are stored as an encrypted opaque payload. What belongs in that
payload is described by the *field spec* an application registers for the
type, which drives the management UI and the validation here. Types with no
registered spec keep working as free-form dictionaries.

Type-specific behaviour beyond storage — testing a Jira connection, listing a
provider's models — is still the host application's job.

Credentials belong to the organization, so any member can list, read (without
secrets) and test them, but only an organization admin can create, change or
delete one. The organization is the one the access token names, and
membership in it is checked on every request.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from typing import Any, Dict, List, Optional
from uuid import UUID

from hop_core.core.rate_limit import limiter
from hop_core.credentials import get_spec, get_specs, public_values, run_test, secrets_set, validate_payload
from hop_core.credentials.fields import CredentialTypeSpec
from hop_core.credentials.testing import CredentialTestResult, CredentialTesterRegistry
from hop_core.db import get_db
from hop_core.models.credential import Credential
from hop_core.schemas.credential import CredentialCreate, CredentialUpdate, CredentialResponse
from hop_core.api.dependencies import (
    CurrentUserContext,
    get_current_active_user,
    get_current_user_context,
    require_org_admin,
)
from hop_core.models.user import User
from hop_core.core.security import encrypt_credentials, decrypt_credentials, validate_server_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/credentials")


def mask_secret(value: str) -> str:
    """Mask a secret string, showing only first 4 and last 4 characters."""
    if not value or len(value) <= 8:
        return "*" * len(value) if value else ""
    return value[:4] + "*" * min(len(value) - 8, 20) + value[-4:]


def _serialize(credential: Credential) -> dict:
    """A credential as the API returns it — never its secrets."""
    spec = get_spec(credential.type)
    try:
        payload = decrypt_credentials(credential.encrypted_data)
    except Exception:
        logger.warning(
            "Could not decrypt credential %s", credential.id, exc_info=True
        )
        payload = {}

    return {
        "id": credential.id,
        "type": credential.type,
        "name": credential.name,
        "created_at": credential.created_at,
        "updated_at": credential.updated_at,
        "values": public_values(spec, payload),
        "secrets_set": secrets_set(spec, payload),
    }


def _assert_payload_complete(type_key: str, payload: dict) -> None:
    missing = validate_payload(get_spec(type_key), payload)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required field(s): {', '.join(missing)}",
        )


#: Field names treated as a destination even when no spec says so — the
#: unregistered, free-form types predate field specs.
_LEGACY_DESTINATION_FIELDS = {"server_url"}


def _destination_fields(spec: Optional[CredentialTypeSpec]) -> set:
    """Fields that decide where a credential's secrets are sent."""
    fields = set(_LEGACY_DESTINATION_FIELDS)
    if spec is not None:
        fields |= {field.name for field in spec.fields if field.type == "url"}
    return fields


def _is_blank(value: Any) -> bool:
    return not str(value or "").strip()


def _require_secrets_with_new_destination(
    spec: Optional[CredentialTypeSpec],
    stored: Dict[str, Any],
    submitted: Dict[str, Any],
) -> None:
    """Refuse to point stored secrets at a new destination without them.

    A blank (or omitted) secret normally means "keep the stored one". Applied
    to a request that also changes the server URL, that rule would send the
    stored token to whichever host the request names — so when a destination
    changes, every stored secret has to be entered again in the same request.

    For a type with no spec, which fields are secret is unknown, so every
    stored field has to be supplied again.
    """
    changed = [
        name for name in _destination_fields(spec)
        if name in submitted
        and str(submitted.get(name) or "").strip() != str(stored.get(name) or "").strip()
    ]
    if not changed:
        return

    if spec is not None:
        guarded = [f.name for f in spec.fields if f.secret]
        labels = {f.name: f.label for f in spec.fields}
    else:
        guarded = [name for name in stored if name not in changed]
        labels = {}

    missing = [
        name for name in guarded
        if not _is_blank(stored.get(name))
        and (_is_blank(submitted.get(name))
             # The legacy guard below treats a masked api_key as "keep".
             or (name == "api_key" and "*" in str(submitted.get(name))))
    ]
    if missing:
        changed_labels = ", ".join(labels.get(name, name) for name in sorted(changed))
        missing_labels = ", ".join(labels.get(name, name) for name in missing)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Changing the {changed_labels} needs the secrets entered again: "
                f"{missing_labels}. The stored values are only ever sent to the "
                "server they were saved with."
            ),
        )


def _assert_destinations_allowed(
    spec: Optional[CredentialTypeSpec],
    payload: Dict[str, Any],
    only: Optional[set] = None,
) -> None:
    """Refuse a destination field that points at a private or internal address.

    Checked when a credential is saved, so it protects every consumer — not
    only hop-core's own clients, which check again before each request, but
    any host-app code that builds requests from the stored URL. A hostname
    that doesn't resolve right now is let through; the check at call time
    still applies.
    """
    labels = {f.name: f.label for f in spec.fields} if spec else {}
    for name in sorted(_destination_fields(spec)):
        if only is not None and name not in only:
            continue
        value = str(payload.get(name) or "").strip()
        if not value:
            continue
        try:
            validate_server_url(value, allow_unresolved=True)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{labels.get(name, name)}: {exc}",
            )


def _member_org_id(context: CurrentUserContext) -> Optional[UUID]:
    """The token's organization, if the user is still a member of it."""
    if not context.user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return context.organization_id if context.organization_role is not None else None


def _get_org_credential(db: Session, credential_id: UUID, org_id: Optional[UUID]) -> Credential:
    credential = None
    if org_id is not None:
        credential = db.query(Credential).filter(
            Credential.id == credential_id,
            Credential.organization_id == org_id,
        ).first()
    if not credential:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found")
    return credential


@router.get("", response_model=List[CredentialResponse])
async def list_credentials(
    context: CurrentUserContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    org_id = _member_org_id(context)
    if org_id is None:
        return []
    credentials = db.query(Credential).filter(
        Credential.organization_id == org_id,
    ).order_by(Credential.type, Credential.name).all()
    return [_serialize(credential) for credential in credentials]


@router.post("", response_model=CredentialResponse)
async def create_credential(
    credential_data: CredentialCreate,
    context: CurrentUserContext = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    current_user = context.user
    org_id = context.organization_id

    existing = db.query(Credential).filter(
        Credential.organization_id == org_id,
        Credential.type == credential_data.type,
        Credential.name == credential_data.name,
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Credential with this name already exists",
        )

    _assert_payload_complete(credential_data.type, credential_data.credentials)
    _assert_destinations_allowed(get_spec(credential_data.type), credential_data.credentials)

    encrypted_data = encrypt_credentials(credential_data.credentials)

    new_credential = Credential(
        user_id=current_user.id,
        organization_id=org_id,
        type=credential_data.type,
        name=credential_data.name,
        encrypted_data=encrypted_data,
        created_by=current_user.email,
    )

    db.add(new_credential)
    db.commit()
    db.refresh(new_credential)

    return _serialize(new_credential)


@router.get("/types", response_model=List[CredentialTypeSpec])
async def list_credential_types(
    current_user: User = Depends(get_current_active_user),
):
    """The credential types this application has registered.

    Drives the management UI: one tab per type (or per group), and a form
    built from each type's fields. An app that registers nothing gets an
    empty list and a UI that says so.
    """
    return get_specs()


@router.get("/{credential_id}", response_model=CredentialResponse)
async def get_credential(
    credential_id: UUID,
    context: CurrentUserContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    credential = _get_org_credential(db, credential_id, _member_org_id(context))
    return _serialize(credential)


@router.put("/{credential_id}", response_model=CredentialResponse)
async def update_credential(
    credential_id: UUID,
    credential_data: CredentialUpdate,
    context: CurrentUserContext = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    credential = _get_org_credential(db, credential_id, context.organization_id)

    if credential_data.name:
        credential.name = credential_data.name

    if credential_data.credentials:
        existing_creds = decrypt_credentials(credential.encrypted_data)
        spec = get_spec(credential.type)
        secret_fields = {f.name for f in spec.fields if f.secret} if spec else set()
        _require_secrets_with_new_destination(spec, existing_creds, credential_data.credentials)
        # Only what this request changes: a stored value saved before this
        # check existed shouldn't block renaming the credential.
        _assert_destinations_allowed(spec, credential_data.credentials, only={
            name for name, value in credential_data.credentials.items()
            if str(value or "").strip() != str(existing_creds.get(name) or "").strip()
        })

        for key, value in credential_data.credentials.items():
            # A secret submitted blank means "keep what is stored" — the form
            # never receives the current value, so it cannot resend it.
            if key in secret_fields and not str(value or "").strip():
                continue
            # Legacy masked-value guard, for callers that echo back a mask.
            if key == "api_key" and value and "*" in value:
                continue
            existing_creds[key] = value

        _assert_payload_complete(credential.type, existing_creds)
        credential.encrypted_data = encrypt_credentials(existing_creds)

    db.commit()
    db.refresh(credential)

    return _serialize(credential)


@router.post("/{credential_id}/test", response_model=CredentialTestResult)
@limiter.limit("10/minute")
async def test_credential(
    request: Request,
    credential_id: UUID,
    context: CurrentUserContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """Check that a credential actually reaches the service it names.

    Rate-limited because every call leaves the building, and an AI provider
    test costs real tokens.

    A credential that cannot connect is a 200 with ``success: false`` — the
    request succeeded, the connection did not, and the UI wants to show why.
    Only a missing credential or an untestable type is an error status.

    Open to every member: it sends the stored secrets only to the destination
    an admin saved, which members cannot change.
    """
    credential = _get_org_credential(db, credential_id, _member_org_id(context))

    if not CredentialTesterRegistry.is_testable(credential.type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Credentials of type '{credential.type}' cannot be tested",
        )

    try:
        payload = decrypt_credentials(credential.encrypted_data)
    except Exception:
        logger.warning("Could not decrypt credential %s for testing", credential.id, exc_info=True)
        return CredentialTestResult(
            success=False,
            message="This credential could not be decrypted. Re-enter its secrets and try again.",
        )

    return await run_test(credential.type, payload)


@router.delete("/{credential_id}")
async def delete_credential(
    credential_id: UUID,
    context: CurrentUserContext = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    credential = _get_org_credential(db, credential_id, context.organization_id)

    db.delete(credential)
    db.commit()

    return {"message": "Credential deleted successfully"}
