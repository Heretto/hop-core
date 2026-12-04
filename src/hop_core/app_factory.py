"""Application factory for hop-core based applications."""

from typing import Callable, List, Optional
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from hop_core.config import configure, get_settings, HopCoreSettings
from hop_core.db import init_engine, init_db
from hop_core.core.rate_limit import limiter
from hop_core.core.validation_errors import validation_exception_handler
from hop_core.core.registration import check_registration_setting
from hop_core.core.startup_checks import check_settings
from hop_core.core.csrf import CSRFMiddleware
from hop_core.core.oauth import init_oauth
from hop_core.core.logging import setup_logging
from hop_core.middleware import SecurityHeadersMiddleware
from hop_core.api.routes import auth, sso, account, organizations, invitations, credentials, agents, admin, superadmin

logger = logging.getLogger(__name__)


def create_hop_app(
    settings_factory: Callable[[], HopCoreSettings],
    extra_routers: Optional[List] = None,
    title: str = "Hop Application",
    description: str = "",
    version: str = "1.0.0",
    include_admin: bool = True,
    include_superadmin: bool = True,
    include_credentials_router: bool = True,
    include_agents_router: bool = True,
    include_heretto_router: bool = True,
    include_dita_router: bool = False,
    include_dtd_sets_router: bool = False,
) -> FastAPI:
    """Create a FastAPI application with hop-core platform routes.

    Args:
        settings_factory: Callable that returns the app settings instance.
        extra_routers: Additional APIRouter instances for domain-specific routes.
        title: Application title for OpenAPI docs.
        description: Application description for OpenAPI docs.
        version: Application version.
        include_admin: Include dev-only admin routes.
        include_superadmin: Include superadmin routes.
        include_credentials_router: Include hop-core's generic credentials router.
            Set to False when the host app provides its own credentials router via
            extra_routers with type-specific sub-routes (e.g. /credentials/jira).
        include_agents_router: Include hop-core's agent configuration router
            (/agents), which backs the HopAgentsComponent management UI.
        include_heretto_router: Include ``/heretto``, which browses a
            Heretto CCMS through the organization's Heretto connections — it
            backs the hop-ui Heretto file browser and file field.
        include_dita_router: Include ``POST /dita/render``, which backs
            ``<hop-dita-content [dita]>``. Requires the ``dita`` extra (lxml).
        include_dtd_sets_router: Include ``/dtd-sets``, where organization
            admins upload their own DITA grammar (the admin page's DTD sets
            section). Requires the ``dita`` extra (lxml).
    """
    configure(settings_factory)
    settings = get_settings()

    # Caught here rather than as a 500 on the first person to sign up.
    if settings.single_org_mode and not (settings.single_org_slug or "").strip():
        raise RuntimeError("SINGLE_ORG_MODE is on but SINGLE_ORG_SLUG is not set.")

    init_engine(settings.database_url, echo=settings.app_debug)

    setup_logging(
        level="DEBUG" if settings.app_debug else "INFO",
        use_json=(settings.app_env == "production"),
    )

    # After logging is set up, so the warnings come out formatted.
    check_registration_setting(settings)
    check_settings(settings)

    init_oauth(
        microsoft_client_id=settings.microsoft_oauth_client_id,
        microsoft_client_secret=settings.microsoft_oauth_client_secret,
        microsoft_tenant_id=settings.microsoft_oauth_tenant_id,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Starting up...")
        await init_db()
        if include_dtd_sets_router:
            from hop_core import dtd_sets
            from hop_core.db import get_session_factory
            db = get_session_factory()()
            try:
                # Processing runs in-process; anything mid-flight died with it.
                if count := dtd_sets.recover_interrupted(db):
                    logger.warning("Marked %d interrupted DTD-set upload(s) as failed", count)
            finally:
                db.close()
        yield
        logger.info("Shutting down...")

    # The interactive docs and schema describe every endpoint to anyone who
    # asks; in production they are off unless ENABLE_API_DOCS says otherwise.
    docs_enabled = settings.enable_api_docs
    if docs_enabled is None:
        docs_enabled = settings.app_env != "production"

    app = FastAPI(
        title=title,
        description=description,
        version=version,
        lifespan=lifespan,
        redirect_slashes=False,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # Rate limiting
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    # FastAPI's default 422 echoes the submitted body — passwords and tokens
    # included. This one reports where and why, never what.
    app.add_exception_handler(RequestValidationError, validation_exception_handler)

    # Middleware stack (order matters — outermost first)
    app.add_middleware(SecurityHeadersMiddleware, enable_hsts=settings.cookie_secure)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key, max_age=300)
    app.add_middleware(CSRFMiddleware)

    # Core routes
    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix, tags=["auth"])
    app.include_router(sso.router, prefix=prefix, tags=["sso"])
    app.include_router(invitations.router, prefix=prefix, tags=["invitations"])
    if include_credentials_router:
        app.include_router(credentials.router, prefix=prefix, tags=["credentials"])
    if include_agents_router:
        app.include_router(agents.router, prefix=prefix, tags=["agents"])
    if include_heretto_router:
        from hop_core.api.routes import heretto as heretto_routes
        app.include_router(heretto_routes.router, prefix=prefix, tags=["heretto"])
    if include_dita_router:
        # Imported here: the route needs lxml, which only the ``dita`` extra installs.
        from hop_core.api.routes import dita
        app.include_router(dita.router, prefix=prefix, tags=["dita"])
    if include_dtd_sets_router:
        from hop_core.api.routes import dtd_sets as dtd_sets_routes
        app.include_router(dtd_sets_routes.router, prefix=prefix, tags=["dtd-sets"])
    app.include_router(account.router, prefix=prefix, tags=["account"])
    app.include_router(organizations.router, prefix=prefix, tags=["organizations"])

    if include_superadmin:
        app.include_router(superadmin.router, prefix=prefix, tags=["superadmin"])

    if include_admin and settings.app_env == "development":
        app.include_router(admin.router, prefix=prefix, tags=["admin"])

    # Domain-specific routes
    if extra_routers:
        for router in extra_routers:
            app.include_router(router, prefix=prefix)

    @app.get("/")
    async def root():
        return {"message": title, "version": version}

    return app
