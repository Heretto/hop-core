# hop-core

A batteries-included platform library for building AI-powered content creation applications on top of [Heretto](https://heretto.com). Drop it into any FastAPI project to get production-ready authentication, multi-tenant organization management, encrypted credential storage, and a matching Angular UI — all wired up and ready to go.

---

## What's included

### Backend (`hop-core` Python package)

| Area | What you get |
|---|---|
| **Auth** | Email/password registration and login, JWT access + refresh tokens, HttpOnly cookies, bcrypt password hashing with automatic rehash |
| **SSO** | Google (client-side ID token) and Microsoft (server-side OIDC) OAuth flows |
| **Organizations** | Multi-tenant model — every user belongs to one or more orgs, role-based access (admin / member), org switching with re-issued tokens |
| **Invitations** | Token-based email invitations for new and existing users, admin-managed pending invites |
| **Credentials** | Org-scoped encrypted credential storage (Fernet / PBKDF2), generic CRUD, and a registry of credential *types* with field specs and connection testers — an app picks which types it offers and gets a working management UI, including a Test button, for them |
| **Agents** | Org-scoped agent configurations — name, a selected AI configuration, markdown context files, reference material (URLs and Heretto files, each with guidance), and a separate feedback memory. CRUD at `/agents`, a chat endpoint for testing one, and `hop_core.agents` (`AgentDefinition`, `AgentRunner`) for running one from a job or workflow |
| **Heretto browsing** | `/heretto` routes that browse a Heretto CCMS through the organization's Heretto connections — repositories, folders, finding files by name, file details, and resolving a pasted file ID, URL or path. They back the hop-ui file browser. See [Choosing files in Heretto](#choosing-files-in-heretto) |
| **Slack** | `hop_core.slack` — post a message to a channel as a `slack` credential's bot, with readable errors, channel validation and markup escaping. See [Posting to Slack](#posting-to-slack) |
| **Account** | Self-service profile updates (email, password, account deletion) |
| **Password reset** | Token-based reset flow with SMTP email delivery |
| **Security** | CSRF double-submit cookie protection, rate limiting per client (proxy-aware, via slowapi), SSRF-safe URL validation, security response headers, 422 responses that never echo submitted values |
| **Admin** | Development-only admin endpoints for inspecting app state |
| **DITA** | `hop_core.dita` (install the `hop-core[dita]` extra) — DITA 1.3 validation with bundled OASIS grammars (`DitaValidator`: DTD validation via `xmllint`, structural fallback, deterministic auto-fixes) and AI-driven correction (`DitaCorrectionService`: validate→correct loop with any injected AI service). For full DTD validation install `xmllint` (`apt-get install libxml2-utils` / `brew install libxml2`) from libxml2 2.10 or earlier, or 2.12 or later; without it — or on libxml2 2.11, which cannot load the DITA grammar — the validator falls back to structural checks. Each root element is validated against its full OASIS technical-content shell; `DitaValidator(dtd_set=DtdSet(...))` validates against another grammar directory instead. Also DITA → HTML rendering modeled on DITA-OT's HTML5 transform (`DitaRenderer`: every topic type, conref/keyref/filtering hooks, output safe to insert into a page), with an opt-in `POST /dita/render` route (`create_hop_app(include_dita_router=True)`). |

Also **DTD sets**: organization admins upload their own DITA grammar — a zip of shells and modules with an XML catalog — and hop-core checks it, indexes its document types (specializations included), and validates against it. See [DTD sets](#dtd-sets).

### Frontend (`@heretto/hop-ui` Angular library)

| Component / Service | What you get |
|---|---|
| `HopLoginComponent` | Login form with SSO button support |
| `HopForgotPasswordComponent` | Forgot-password request form |
| `HopResetPasswordComponent` | Token-based password reset form |
| `HopAcceptInvitationComponent` | Invitation acceptance flow (new and existing users) |
| `HopSsoCallbackComponent` | Handles OAuth redirect callbacks |
| `HopAccountComponent` | Profile editor (email, password change) |
| `HopAdminComponent` | Organization administration with a section nav: General (organization name), Users (members, invitations) and, when the app mounts them, DTD sets |
| `HopDtdSetsComponent`, `HopDtdSetDetailComponent`, `HopDtdUploadDialogComponent` + `HopDtdSetService` | DTD set administration — the organization default, the sets list, upload with live processing steps, and each set's warnings, document types, versions and usage |
| `HopCredentialsComponent` | Credential management — a tab per registered type, forms built from each type's declared fields, one-click connection testing |
| `HopAgentsComponent` + `HopAgentEditorComponent` | Agent management — a list page plus a full create/edit page with tabs for the AI configuration, context files, references, memory, and a chat panel for testing the agent |
| `HopHerettoFileFieldComponent`, `openHerettoFileBrowser()` + `HopHerettoService` | Choosing content in Heretto — one file, several files, or a folder. A form field that takes a pasted ID, URL or path or opens the browser, and the browser dialog itself: repositories, folders, find by name, details, limited to the kinds you accept |
| `HopDitaContentComponent` + `HopDitaService` | `<hop-dita-content>` shows rendered DITA — `[html]` from your backend's `DitaRenderer`, or `[dita]` rendered via `POST /dita/render` — styled by the theme, with in-topic links scrolling in place and other links reported through `(linkClick)` |
| `HopMainLayoutComponent` | App shell with sidebar navigation, header, and router outlet. The sidebar can be pinned open or collapsed to an icon rail that springs open on hover; each user's choice is remembered, and `navMode` sets the default |
| `HopAuthService` | Reactive auth state, token refresh, login/logout |
| `hopAuthGuard` | Route guard — redirects unauthenticated users to login |
| `hopAdminGuard` | Route guard — restricts routes to org admins |
| `HopAuthInterceptor` | Attaches Bearer token and handles 401 refresh automatically |

---

## Quick start — run the demo

The `demo/` directory is a working full-stack app you can launch with a single command.

**Prerequisites:** Python 3.11+, Node 18+, `uvicorn` (`pip install uvicorn[standard]`)

```bash
git clone https://github.com/Heretto/hop-core.git
cd hop-core
make demo
```

The script installs dependencies, generates secrets, picks free ports, starts both servers, and opens the app in your browser.

Alternatively with Docker Compose:

```bash
cd demo
docker compose up --build
# Backend → http://localhost:8000
# Frontend → http://localhost:80
```

---

## Using hop-core in your own app

> **Read [`AGENTS.md`](AGENTS.md) first.** It is a short integration checklist
> covering the failure modes that bite every new hop-core app — filesystem-path
> dependencies, the required settings that have no defaults, the icon font the
> theme does not ship, and the Angular/CSP interaction that silently disables
> your entire stylesheet. Each item is a command you can run.

### 1. Install

```bash
pip install "hop-core @ git+https://github.com/Heretto/hop-core.git@v0.1.4"
```

Pin to a release tag rather than tracking `main`, so builds are reproducible.
In `requirements.txt`:

```
hop-core @ git+https://github.com/Heretto/hop-core.git@v0.1.4
```

Never install from a local path (`file:///…`) in a committed dependency file —
it works only on the machine that wrote it and can never resolve inside a
Docker build.

### 2. Define your settings

Subclass `HopCoreSettings` to add app-specific config and point it at your `.env`:

```python
from functools import lru_cache
from hop_core.config import HopCoreSettings

class AppSettings(HopCoreSettings):
    my_custom_setting: str = "default"

@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()
```

**Required environment variables:**

| Variable | Description |
|---|---|
| `APP_SECRET_KEY` | Secret for session signing (32+ chars; in production a shorter or placeholder value stops the app from starting) |
| `JWT_SECRET_KEY` | Secret for JWT signing (32+ chars; same check) |
| `ENCRYPTION_KEY` | Key for credential encryption (16+ chars) |
| `DATABASE_URL` | SQLAlchemy URL, e.g. `sqlite:///./app.db` or `postgresql://...` |
| `REDIS_URL` | Redis URL (reserved for future rate limiting backend) |

**Optional variables (with defaults):**

```env
CORS_ORIGINS=http://localhost:4200
COOKIE_SECURE=false     # production warns at startup until this is true
ENABLE_API_DOCS=        # /docs, /redoc, /openapi.json; unset: off only with APP_ENV=production
SMTP_HOST=
SMTP_FROM_EMAIL=

# Sign-in and organizations: see "Authentication modes" below
SSO_ONLY=false          # true (preferred in production): SSO is the only way in
GOOGLE_OAUTH_CLIENT_ID=
MICROSOFT_OAUTH_CLIENT_ID=
MICROSOFT_OAUTH_CLIENT_SECRET=
MICROSOFT_OAUTH_TENANT_ID=common
OAUTH_REDIRECT_BASE_URL=   # defaults to the first CORS_ORIGINS entry
ALLOWED_EMAIL_DOMAINS=     # comma-separated; limits who can create an account
SINGLE_ORG_MODE=false   # true: every new user joins one organization
SINGLE_ORG_SLUG=
SINGLE_ORG_NAME=        # defaults to the slug in title case
REGISTRATION=           # open | invite; unset: invite in SINGLE_ORG_MODE without ALLOWED_EMAIL_DOMAINS

# Rate limiting behind a reverse proxy: see AGENTS.md §13
TRUSTED_PROXIES=127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7
```

### 3. Create the app

```python
from hop_core.app_factory import create_hop_app

app = create_hop_app(
    settings_factory=get_settings,
    title="My App",
    version="1.0.0",
)
```

`create_hop_app` registers all platform routes under `/api/v1`, wires up CORS, CSRF, sessions, rate limiting, and runs `CREATE TABLE IF NOT EXISTS` on startup.

**Options:**

```python
app = create_hop_app(
    settings_factory=get_settings,
    extra_routers=[my_domain_router],   # additional APIRouters
    include_admin=True,                 # dev-only admin routes (default: True)
    include_superadmin=True,            # superadmin routes (default: True)
    include_credentials_router=True,    # generic credentials CRUD (default: True)
                                        # set False if you add type-specific routes
    include_agents_router=True,         # agent configuration CRUD (default: True)
    include_heretto_router=True,        # /heretto: browse Heretto for the file picker (default: True)
    include_dita_router=False,          # POST /dita/render (needs the dita extra)
    include_dtd_sets_router=False,      # /dtd-sets: uploaded DTD sets (needs the dita extra)
)
```

### 4. Wire up the Angular UI

Install the packaged library from a hop-core release:

```jsonc
// package.json
"@heretto/hop-ui": "https://github.com/Heretto/hop-core/releases/download/v0.1.4/heretto-hop-ui-0.1.4.tgz"
```

npm cannot install this package from a git URL (it lives in `ui/`), and the
`vX.Y.Z.tar.gz` GitHub attaches to every release is not an npm package — see
[`DESIGN-SYSTEM.md`](DESIGN-SYSTEM.md) §1. Resolving the library from source
through a `tsconfig` `paths` alias is for work **inside this repo only**: a path
reaching outside the project resolves on one machine and never in a Docker build.

Configure routes and the auth interceptor:

```typescript
// app.routes.ts
import { hopAuthGuard, hopAdminGuard } from '@heretto/hop-ui';
import { HopLoginComponent, HopMainLayoutComponent } from '@heretto/hop-ui';

export const routes: Routes = [
  { path: 'login', loadComponent: () => HopLoginComponent },
  {
    path: '',
    canActivate: [hopAuthGuard],
    loadComponent: () => ShellComponent,
    children: [
      { path: 'account', loadComponent: () => HopAccountComponent },
      { path: 'admin', canActivate: [hopAdminGuard], loadComponent: () => HopAdminComponent },
    ],
  },
];

// app.config.ts
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { hopAuthInterceptor } from '@heretto/hop-ui';

export const appConfig: ApplicationConfig = {
  providers: [
    provideHttpClient(withInterceptors([hopAuthInterceptor])),
  ],
};
```

Apply the design system. It ships with `@heretto/hop-ui` (Angular 22 / Material
M3) — two steps give every hop-core app a consistent look and feel:

**a. Load the fonts** in your `src/index.html` `<head>` (Inter, Roboto Mono,
Material Symbols Rounded — the theme points `<mat-icon>` at the Symbols face,
so icons render in the light, unfilled line style):

The package does **not** ship these fonts — loading them is the application's
job, and Material Symbols is load-bearing: if it fails to load, every icon
renders its ligature name instead of a glyph. Allow `fonts.googleapis.com`
(`style-src`) and `fonts.gstatic.com` (`font-src`) in any CSP.

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,100..900;1,14..32,100..900&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,300..500,0..1,0&display=block" rel="stylesheet">
```

**b. Include the theme** in your global stylesheet — one mixin themes the whole
app (design tokens, the Material M3 theme + `--mat-sys-*` bridge, base styles,
and component overrides):

```scss
// styles.scss
@use '@heretto/hop-ui/theme' as hop;

@include hop.hop-core-theme();
```

**[`DESIGN-SYSTEM.md`](DESIGN-SYSTEM.md) is the complete, self-contained
design-system reference** — every token with its value, the full component/API
inventory, a copy-paste app skeleton, and the do/don't rules. Written for both
humans and AI coding agents, so nothing requires scanning the source.
[`ui/README.md`](ui/README.md) is the shorter orientation doc.

---

## Authentication modes

By default anyone can create an account with an email and password, and each
new account gets its own organization. Two settings change that, and they are
often used together.

### SSO only (recommended for production)

`SSO_ONLY=true` makes your identity provider the only way in, so sign-in,
password policy and offboarding stay with the organization's provider instead
of living in each app. With it on:

- The backend refuses (403) everything that signs in with or sets a password:
  sign-up, login, forgot/reset password, password-based invitation acceptance,
  and password or email changes on `PUT /account/me`.
- The hop-ui login page shows only the provider buttons, the invitation page
  sends invitees through SSO and back before they join, and the account page
  says the email and sign-in are managed by the provider.

**1. Configure at least one provider.** With none configured, nobody can sign in.

*Google* — sign-in happens in the browser and the backend verifies the ID token,
so there is no client secret. Accounts whose Google email is not verified are
refused.

```env
GOOGLE_OAUTH_CLIENT_ID=1234567890-abc.apps.googleusercontent.com
```

In Google Cloud Console, add your frontend's origin (e.g.
`https://app.example.com`) to the OAuth client's **Authorized JavaScript origins**.

*Microsoft (Entra ID)* — a server-side redirect flow.

```env
MICROSOFT_OAUTH_CLIENT_ID=00000000-0000-0000-0000-000000000000
MICROSOFT_OAUTH_CLIENT_SECRET=...
MICROSOFT_OAUTH_TENANT_ID=00000000-0000-0000-0000-000000000000
OAUTH_REDIRECT_BASE_URL=https://app.example.com
```

In the app registration, add the redirect URI
`{OAUTH_REDIRECT_BASE_URL}/api/v1/auth/sso/microsoft/callback`. The base URL is
your frontend's public origin (it defaults to the first `CORS_ORIGINS` entry),
so the frontend must route `/api` to the backend.

> **Set your own tenant ID.** The default, `common`, accepts any Microsoft
> account. When a token has no `email` claim the callback falls back to
> `preferred_username`, which is not a verified address in a multi-tenant
> sign-in, and accounts are matched by email — so with `common` someone could
> sign in as an existing user.

**2. Optionally limit who can create an account:**

```env
ALLOWED_EMAIL_DOMAINS=example.com,example.org
```

This applies to first-time sign-ins; existing accounts are unaffected.

**3. Turn it on:**

```env
SSO_ONLY=true
```

Then check `GET /api/v1/auth/sso/providers` reports `"sso_only": true` and at
least one provider as `true`, and sign in through SSO on the deployed app as an
existing admin before telling anyone else.

**Moving an existing app over.** Existing password users keep their account by
signing in through SSO with the same email: the identity is linked, not
duplicated. Check every administrator has an identity at the provider first —
anyone who doesn't is locked out. Open password sessions end at their next token
refresh (within 15 minutes) for accounts that have never signed in through SSO.

**Invitations** still work: the invitee signs in through SSO and then joins, as
long as the signed-in email matches the invitation.

### Single organization

`SINGLE_ORG_MODE=true` puts every new account in one organization instead of
creating one per user — for an app that serves a single company or team.

```env
SINGLE_ORG_MODE=true
SINGLE_ORG_SLUG=acme
SINGLE_ORG_NAME=Acme Corporation   # optional
```

- **Fresh installs need no setup.** If no organization has `SINGLE_ORG_SLUG`, the
  first sign-up creates it, named `SINGLE_ORG_NAME` or the slug in title case
  (`acme-corp` → "Acme Corp"). An existing organization with that slug is used
  as is.
- **The first person to join becomes its admin**; everyone after joins as a
  member.
- **Sign-up is invitation-only unless you say otherwise.** Here, signing up
  makes you a member of the one organization, so with no `ALLOWED_EMAIL_DOMAINS`
  hop-core defaults `REGISTRATION` to `invite`: the first account can still sign
  up (and becomes admin), and everyone after that joins through an invitation.
  Uninvited password and SSO sign-ups get a 403, and the login page stops
  offering "Create account". An SSO sign-in whose email has a pending
  invitation is let through. With `ALLOWED_EMAIL_DOMAINS` set, sign-up stays
  open to those domains. `REGISTRATION=open` restores open sign-up (and logs a
  warning at startup); `REGISTRATION=invite` also works without
  `SINGLE_ORG_MODE`. `GET /auth/sso/providers` reports `self_registration`.
- **Password and SSO sign-ups both join it** — nobody gets a personal
  organization. The registration form drops its organization-name field.
- **Only new accounts are added.** Users who existed before the mode was turned
  on keep their current memberships.
- The app refuses to start if `SINGLE_ORG_MODE` is on without a `SINGLE_ORG_SLUG`.

### Recommended production setup

For an internal app serving one company, combine the two:

```env
SSO_ONLY=true
MICROSOFT_OAUTH_CLIENT_ID=...
MICROSOFT_OAUTH_CLIENT_SECRET=...
MICROSOFT_OAUTH_TENANT_ID=<your tenant ID>
OAUTH_REDIRECT_BASE_URL=https://app.example.com
ALLOWED_EMAIL_DOMAINS=example.com
SINGLE_ORG_MODE=true
SINGLE_ORG_SLUG=example
SINGLE_ORG_NAME=Example Inc.
COOKIE_SECURE=true
```

The first colleague to sign in becomes the organization's admin and can invite
the rest. `demo/backend/.env.example` lists all of these with setup notes, and
[`AGENTS.md`](AGENTS.md) §11 covers checking an SSO-only deployment.

## Credentials

A credential is an encrypted payload plus a **type**. hop-core does not know
what a Jira token is — an application registers the types it offers, each with
a *field spec*, and that one registration drives everything: the management
UI's form, the API's validation, and which fields are safe to return.

**Who can do what.** Credentials belong to the organization. Any member can
list them (without secrets) and run a connection test; only an **organization
admin** can create, edit or delete one (403 otherwise), and the hop-ui page
hides those actions from members. The organization is the one the access token
names, and membership in it is checked on every request.

**A new destination needs the secrets again.** On update, a blank or omitted
secret normally keeps the stored one. That rule does not apply when the same
request changes a `url`-typed field (or `server_url`): every stored secret must
be entered again, or the update is refused with a 400 — otherwise changing the
server URL would hand the stored token to whichever host it now names. For a
type with no field spec, every stored field must be supplied again. The edit
form asks for the secrets as soon as a URL field changes.

```python
from hop_core.credentials import AI_PROVIDER_TYPES, register_builtin_types

register_builtin_types("jira", "heretto", "slack", *AI_PROVIDER_TYPES)
```

hop-core ships the kinds of credential its apps have needed so far. Register the
subset that makes sense for your app — anything you leave out never appears in
the UI.

| Built-in type | Tab | Fields | Connection test |
|---|---|---|---|
| `jira` | Jira | Server URL, Email, API Token *(secret)* | `GET /rest/api/3/myself` |
| `heretto` | Heretto | Server URL, Username, API Token *(secret)* | authenticated `GET /rest/branches/` (Basic auth: username + API token) |
| `slack` | Slack | Bot Token *(secret)* — a Slack app's Bot User OAuth Token (`xoxb-…`) with `chat:write` | `POST https://slack.com/api/auth.test` (Bearer token); posts nothing |
| `anthropic`, `openai`, `gemini` | AI Providers | API Key *(secret)*, Model | a 16-token completion |

The three AI provider types share a `group`, so they render as **one** "AI
Providers" tab with a provider picker rather than three tabs. They are also
marked `is_ai_configuration`, which is what makes them selectable as an
[agent's](#agents) model configuration — one registration, both behaviours.

Declare your own types the same way, with an optional tester:

```python
from hop_core.credentials import CredentialTesterRegistry, CredentialTestResult

CredentialTypeRegistry.register("zendesk", label="Zendesk", icon="support_agent", fields=[
    {"name": "subdomain", "label": "Subdomain", "summary": True},
    {"name": "api_token", "label": "API Token", "type": "password", "secret": True},
])

async def test_zendesk(payload) -> CredentialTestResult:
    ...  # returns CredentialTestResult(success=..., message=...)

CredentialTesterRegistry.register("zendesk", test_zendesk)
```

### Testing a connection

Every built-in type ships a tester, registered alongside the type — importing
the type is all it takes to get a working **Test** button. A type with no
tester simply does not show one (`testable: false` on its spec).

`POST /credentials/{id}/test` decrypts the credential, calls the service, and
returns `{success, message, details, exchange, tested_at}`. A credential that
cannot connect is a **200 with `success: false`**, not an HTTP error: the
request worked, the connection did not, and the UI wants to show why.

`exchange` is what makes a failure actionable — the method and URL called, the
HTTP status, how long it took, and the service's own response body:

```jsonc
{
  "success": false,
  "message": "Anthropic rejected the API key.",
  "exchange": {
    "method": "POST",
    "url": "https://api.anthropic.com/v1/messages",
    "status_code": 401,
    "response_body": "{\"type\":\"error\",\"error\":{\"type\":\"authentication_error\",\"message\":\"API key is invalid.\"}}",
    "body_truncated": false,
    "duration_ms": 135
  }
}
```

The Test button opens a dialog that renders this — status, timing, the request
line, and the response body pretty-printed in a code panel with a Copy button.
The row's status chip reopens the last result. `exchange` is `null` when no
request was made (a URL refused by validation, a missing field), and the dialog
says so rather than showing an empty panel.

Four things the testers do deliberately:

- **User-supplied hosts go through `validate_server_url`** — the Jira and
  Heretto URLs come from a form, so they are checked against loopback, link-local
  and RFC-1918 ranges when the credential is **saved** (every `url`-typed field,
  and `server_url` on unregistered types; a 400 names the field) and again before
  any request. The save-time check protects host-app code that builds its own
  requests from a stored URL; it lets through a hostname that doesn't resolve at
  that moment, since the call-time check still applies. A test against `https://169.254.169.254`
  fails with "URL must not point to a private or internal address" and makes no
  request at all.
- **Redirects are never followed.** A redirect is the simplest way for a host
  that passed that check to hand the request to one that would not have; a 3xx
  is reported as a failure instead.
- **Nothing secret reaches the result.** Messages say what happened, never what
  was sent, and an unexpected exception is logged server-side and reported
  generically rather than echoed. The response body is passed through verbatim
  but scrubbed of the credential's own secret values first — some APIs echo the
  request back, key and all — and truncated to 4000 characters.
- **The endpoint is rate-limited to 10/minute.** Every call leaves the building
  and an AI provider test costs real tokens.

Field flags that matter:

- **`secret: True`** — write-only. Never returned by any endpoint; a response
  says only *which* secret fields are set (`secrets_set`), never a value, not
  even masked. Submitting one blank on update keeps the stored value, which is
  how the edit form works without ever holding the secret.
- **`summary: True`** — shown as a column in the credential list.
- **`required`** — enforced on create and update. A type with no registered
  spec is not validated at all, so existing free-form credentials keep working.

### Managing credentials in the UI

`HopCredentialsComponent` is the whole page — a tab per type or group, a table
with each type's summary columns, and an add/edit dialog whose form is built
from the field spec. It needs no configuration; it renders whatever the backend
registered.

```typescript
{ path: 'credentials', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopCredentialsComponent) },
```

### Posting to Slack

Register the `slack` type, then post as a stored credential's bot with
`hop_core.slack`:

```python
from hop_core.slack import (
    SlackError, clean_channel, escape, post_message, token_from_credential,
)

channel = clean_channel(form.channel)      # "#docs-feedback", "docs-feedback" or "C0123ABCD"
token = token_from_credential(credential)  # a Credential row of type "slack"
post_message(token, channel, f"New comment: {escape(comment)}")
```

- **`post_message(token, channel, text, *, transport=None)`** calls
  `chat.postMessage` with link and media unfurling off. It is synchronous, so it
  runs as is from a background thread (wrap it in `asyncio.to_thread` from async
  code). Requests go only to `https://slack.com/api/`, time out after 10 s, and
  never follow redirects. `transport` takes an `httpx.MockTransport` in tests.
- **`token_from_credential(credential)`** decrypts the credential and returns
  its bot token. It raises `SlackError` when the credential can't be decrypted
  (the server's `ENCRYPTION_KEY` has changed — re-enter it under Credentials) or
  has no token.
- **`escape(text)`** replaces `&`, `<` and `>`. Run anything a user typed
  through it so it can't create `@channel` mentions or links.
- **`clean_channel(channel)`** accepts a channel name, with or without `#`, or a
  channel id, and raises `SlackChannelError` (a `ValueError`) otherwise.

Every failure raises **`SlackError`**, whose message is written for people —
show it as is. Slack's error codes become sentences (`not_in_channel` → "The
app isn't in that channel. Invite it there (/invite @app)."; unknown codes →
"Slack said: <code>."), and the table is `hop_core.slack.ERROR_MESSAGES`. HTTP
429 and Slack's `ratelimited` raise the subclass **`SlackRateLimitError`**.
Network failures read "Couldn't reach Slack (<ExceptionName>)."

---

## Agents

An **agent** is a reusable, organization-scoped configuration:

| Part | What it is |
|---|---|
| **Name** and description | How jobs and workflows refer to the agent |
| **AI configuration** | The model the agent runs on, selected from configurations established separately — one `ai_configuration_id`, one select box |
| **Context files** | Markdown documents the agent is given as reference on every run — style guides, templates, domain background |
| **References** | Reference material, each with optional guidance on how to use it: URLs the agent may read, and files in Heretto — style guides, information models and terminology included in every run, general content read on demand. See [Reference material](#reference-material) |
| **Feedback memory** | What the agent has learned from feedback on past work, kept deliberately separate from context files: context is what the agent was given, memory is what it has picked up |

### Reference material

Each reference carries optional **guidance** — the operator's note on how the
agent should use it ("check product names against this", "only for API
facts") — which goes into the prompt beside it.

**URLs.** A URL prefix the agent may fetch with its `read_url` tool. An entry
covers the pages beneath it, and a leading `*.` on the host covers subdomains.

**Heretto files.** A topic or map in Heretto CCMS, read through a *Heretto
connection* — an ordinary [credential](#credentials) of type `heretto` (server
URL, username, API token). The editor's [Heretto file field](#choosing-files-in-heretto)
accepts a **file ID**, a **Heretto URL containing one**, or a **repository
path** such as `master/product/documents/guides/style.dita`, and checks it
against Heretto before it can be added — or **Browse…** finds the file in
Heretto's folders. A **map reads as every topic it links to**, in map order and
following submaps: a map is a collection of links, and whoever picks one means
the content it collects. Content reaches the model as readable text converted
from the DITA — headings, lists, tables, glossary entries.

A Heretto reference's **type** decides how it reaches the agent:

| Type | Delivery |
|---|---|
| Style guide | Included in full in every run, framed as rules to follow |
| Information model | Included in full in every run, framed as the structures content must conform to |
| Terminology / glossary | Included in full in every run, framed as terms to use consistently |
| General content | Listed in the prompt; the agent reads it with its `read_heretto` tool when a task needs it |

Included references are fetched before each run through a short-lived cache
(10 minutes, per process), so a test chat does not refetch them on every
message. One reference is capped at 300 topics and 200,000 characters; a cap
that is hit, or a linked topic that cannot be read, is noted in the text the
agent sees rather than failing the run. A reference that cannot be loaded at
all — Heretto unreachable, connection deleted — is reported to the agent as
missing. Conrefs and keyrefs are not resolved.

> The cache is the seam for smarter caching later: a cache that stores a
> compressed digest of a large reference in place of its full text plugs in as
> a `ReferenceCache` without the runner changing.

**API.** Agents carry a `references` list; sending it replaces the whole list.
`permitted_urls` still works for older clients — sending it alone replaces the
URL references and keeps the Heretto ones — and is still returned. Agents saved
before references existed read their old URL list as URL references until they
are next saved. `GET /agents/heretto-connections` lists the organization's
Heretto connections, and `POST /agents/heretto/resolve` checks an identifier:

```jsonc
// → POST /agents/heretto/resolve
{"credential_id": "…", "identifier": "master/product/documents/guides/style.dita"}
// ← 200
{"file_id": "…", "title": "House style", "name": "style.dita",
 "path": "master/product/documents/guides/style.dita", "is_map": false}
```

Deleting a Heretto connection does not delete the references using it; they
show as unavailable until removed.

### The model configuration is established separately

An **AI configuration** is an ordinary [credential](#credentials) whose type
was registered as an AI type — `anthropic`, `openai` and `gemini` are, out of
the box. Its *type* is the provider, and its payload carries the API key and
the model. Create one in the credentials UI, or through the API:

```jsonc
// POST /credentials — the same generic endpoint as any other credential
{"type": "anthropic", "name": "Anthropic - Opus 5",
 "credentials": {"api_key": "sk-ant-...", "model": "claude-opus-5"}}
```

An agent then points at one. `GET /agents/ai-configurations` lists what is
available — id, name, provider, provider label, and model, **never the API
key** — which is exactly what the editor's single select box renders. Several
agents can share one configuration, so rotating a key or moving to a new model
is one edit in one place.

Deleting a configuration does not delete the agents using it: the reference is
set to null and they show as unconfigured.

**Agents do nothing on their own.** A job or workflow gives one input and
instructions and receives its output back:

```python
from hop_core.agents import (
    AgentDefinition, AgentRequest, AgentRunner, heretto_reference_source,
)
from hop_core.models.agent import Agent

agent = db.query(Agent).filter(Agent.id == agent_id).one()
definition = AgentDefinition.from_model(agent)

result = await AgentRunner(
    ai_service,
    # Reads Heretto references through the organization's own connections.
    # Without it, Heretto references are reported to the agent as unavailable.
    reference_source=heretto_reference_source(agent.organization_id, db),
).run(
    definition,
    AgentRequest(instructions="Write the release notes", input=merged_prs),
)
result.output  # what the workflow does something with
```

`AgentDefinition` composes the system prompt from the agent's description,
context files, references, and feedback memory, and resolves the selected
AI configuration into `definition.ai_configuration` (`credential_id`,
`provider`, `model` — no API key). `AgentRequest` supplies the per-run
instructions and input, plus `temperature` / `max_tokens`: the configuration
owns *which* model, the job owns *how hard it thinks*. Running an agent with no
configuration raises `AgentNotConfigured` rather than quietly falling back to a
service default.

`max_tokens` bounds everything the model emits for the reply, its thinking
included: Claude 5, OpenAI's o-series and Gemini 2.5+ think before they answer,
and that thinking counts against the budget, so size it for thinking plus text
(a one-page report can take 3–4k tokens). The result says what the model did:
`result.stop_reason` (the vendor's own value — `end_turn` / `max_tokens`,
`stop` / `length`, `STOP` / `MAX_TOKENS`), `result.input_tokens`,
`result.output_tokens` and `result.thinking_tokens`. A reply cut off before any text raises
`AiProviderError` saying the budget ran out, as does a model that keeps calling
tools without answering; a reply cut off mid-text comes back with its
`stop_reason` saying so, for the app to decide about.

`ai_service` is any object with an `async generate(request) -> result` method
exposing `.content` (`hop_core.ai.SupportsGenerate`) — hop-core does not pick a
model vendor and fetches no keys; the host app's service decrypts the
credential named by `credential_id` itself. A service that also has
`generate_with_tools(request, executor)` gets tool calls: `request.tools` lists
what is on offer (`read_url`, `read_heretto`), and it calls `executor(name,
args)` for each call the model makes.

Before fetching a URL on the agent's behalf, check it against the agent's list:

```python
if definition.is_url_permitted(url):
    ...
```

### Testing an agent

`POST /agents/{id}/chat` runs the agent against a conversation so you can see
how it actually behaves — same composed system prompt, same AI configuration,
same context and memory a job would get. The whole conversation goes up each
time and **nothing is stored**: a test session lives in the browser and leaves
no trace on the agent.

```jsonc
// → POST /agents/{id}/chat
{"messages": [{"role": "user", "content": "Summarise PR #12"}]}

// ← 200
{"message": {"role": "assistant", "content": "…"},
 "provider": "anthropic", "model": "claude-opus-5",
 "ai_configuration_name": "Anthropic — Opus 5",
 "system_prompt": "You are Release Notes Writer.\n\n…"}
```

The reply carries the composed `system_prompt` back, because when an agent
misbehaves the first question is always *what was it actually told*.

A vendor failure comes back as **502 with the vendor's own words** —
`Anthropic returned HTTP 401: API key is invalid.` — rather than a generic
error. The endpoint is rate-limited to 30/minute; every message is a paid call.

**This is the one place hop-core talks to a model vendor.** Registering an AI
credential type also registers a generator for it, and the chat endpoint builds
a `CredentialAiService` from the agent's stored configuration:

```python
from hop_core.agents import AiProviderRegistry, CredentialAiService

# Bring your own vendor:
AiProviderRegistry.register("bedrock", generate_with_bedrock)
```

Everything else stays injectable — `AgentRunner` still takes any
`SupportsGenerate`, so a job pipeline can keep using the app's own client.

### Managing agents in the UI

Agent management is two pages: `HopAgentsComponent` lists them, and
`HopAgentEditorComponent` creates and edits one on its own full page — tabs for
the AI configuration, context files, references, and memory. Editing is a
page rather than a dialog because an agent is a substantial thing to author,
and the page has room to grow.

In the list, **clicking an agent opens it** — there is no Edit button, and the
overflow menu holds duplicate, activate and delete.

The editor's five tabs are Configuration, Context, References, Memory and
**Test**. Test is the chat panel: send a message, see the reply, and expand the
system prompt that produced it. It tells you plainly when it cannot
run — the agent is unsaved, has no AI configuration, or has unsaved edits that
the conversation will not reflect.

Mount both with the exported routes:

```typescript
import { HOP_AGENT_ROUTES } from '@heretto/hop-ui';

{ path: 'agents', children: HOP_AGENT_ROUTES },   // '', 'new', ':agentId'
```

`HOP_AGENT_ROUTES` is componentless, so its pages render in whatever outlet
already holds the list — no nested `<router-outlet>` needed. The editor
navigates back relatively, so mounting the set under any path works.

---

## Choosing files in Heretto

Apps that act on content in Heretto — publish a map, check topics against a
style guide — need the user to pick a file. `<hop-heretto-file-field>` is the
form control for that, and `openHerettoFileBrowser()` the dialog behind it.
Both go through the organization's Heretto connections (credentials of type
`heretto`), so there is nothing to configure beyond adding one under
Credentials.

```ts
import { HopHerettoFileFieldComponent, HerettoFile } from '@heretto/hop-ui';

sourceMap = new FormControl<HerettoFile | null>(null, Validators.required);
```
```html
<hop-heretto-file-field label="Source map" hint="The map this app publishes."
    purpose="Choose the map to publish" [accept]="['map']" required
    [formControl]="sourceMap"></hop-heretto-file-field>
```

Empty, the field takes a pasted file ID, Heretto URL or repository path and
checks it against Heretto, or **Browse…** opens the browser. A wrong path says
what the folder does contain and offers to browse it. Chosen, it shows the
file's title, location, type and connection, with **Change** (reopens the
browser at that file) and **Remove**. The value is a `HerettoFile` — store at
least `credential_id` and `id`, and read the file on the server through that
credential: `async with HerettoClient.from_payload(payload) as c: await
c.get_content(id)`, with `payload` the decrypted credential.

The **browser** opens where the user last was for that connection. It has a
repository select, breadcrumbs, a way to type or paste a folder path, and
**Find by name**: it filters the open folder as you type, and with **Include
subfolders** it searches the folder and everything below it. Files outside
`accept` (`map`, `topic`, `image`, `other`) show but can't be chosen. The side
pane shows the selected file's title, location, last-modified date and ID,
with a link to open it in Heretto. Double-click chooses a file.

```ts
openHerettoFileBrowser(this.dialog, { purpose: 'Choose a style guide', accept: ['topic', 'map'] })
  .subscribe(file => { if (file) { /* … */ } });
```

**Several files, or a folder.** `selection` picks what is chosen — `'file'`
(the default), `'files'` or `'folder'` — on the field and the browser alike:

```html
<hop-heretto-file-field selection="files" label="Topics to review" [accept]="['topic']"
    [formControl]="topics"></hop-heretto-file-field>      <!-- HerettoFile[] -->
<hop-heretto-file-field selection="folder" label="Output folder"
    [formControl]="outputFolder"></hop-heretto-file-field> <!-- HerettoFolder | null -->
```

Choosing **files**, rows get checkboxes and choices are kept while moving
between folders and searching; the side pane lists what's chosen, and the
button counts it ("Select 3 files"). The field lists the files, each with
Remove; pasting or browsing adds more, and browsing opens with the current
files already chosen. Choosing a **folder**, the user opens it and selects it:
files show greyed, and the side pane describes the open folder. A pasted
folder ID, Heretto URL or full repository path
(`master/product/documents/guides`) works too. A `HerettoFolder` carries `id`,
`name`, `path`, `branch`, `repository` and the connection.

Without a field, `openHerettoFilesBrowser(dialog, data)` emits `HerettoFile[]`
and `openHerettoFolderBrowser(dialog, data)` a `HerettoFolder`.

**Search is by name, not content.** Heretto's full-text search does not
accept API-token requests, so searching walks the folder tree on the server,
a level at a time. It is bounded — 300 folders, 12 levels, 200 matches, 20
seconds — and says when it stopped early, since a bounded search that found
nothing is not proof there is nothing. Searching from a subfolder is faster.
`HerettoClient.find_by_name` is the one place to swap in a token-friendly
search when one exists.

The routes are mounted by default (`create_hop_app(include_heretto_router=False)`
turns them off). Any member of the organization can browse through any of its
Heretto connections, with the connection's account's permissions. Heretto
failures answer 400 with `detail = {message, reason, folder_id}` — `reason` is
`credentials` when Heretto rejected the connection, and `folder_id` is where a
typed path went wrong.

## DTD sets

Organizations can validate DITA against their own grammar — specializations,
constrained shells, their own domains — instead of only the OASIS DITA 1.3
grammar hop-core bundles. An admin uploads it under **Administration › DTD
sets**; apps and agents validate against it from then on.

Mount the routes and install the `dita` extra (and `xmllint`, see the DITA
row above):

```python
app = create_hop_app(settings_factory=get_settings, include_dtd_sets_router=True)
```

**What a package is.** One zip per set, with folder structure kept so relative
references keep working: every `.dtd`, `.mod` and `.ent` file the document
types need, and a `catalog.xml` mapping public IDs to files (the catalog
nearest the root is used; `nextCatalog` is followed). Zipping a DITA-OT
plugin's `dtd` folder works as is.

**What happens to it.** Processing runs in the background after the upload
returns, and the upload dialog shows each step:

1. **Upload received** — up to `DTD_UPLOAD_MAX_MB` (default 50).
2. **Unpack archive** — paths outside the package, symlinks and oversized
   contents are refused.
3. **Find XML catalog** — a public ID mapped to two files is a warning; the
   first entry wins, as catalog resolution does.
4. **Resolve references** — every catalog entry and every external parameter
   entity a grammar file uses must reach a file; ones that don't are warnings
   with file and line.
5. **Compile grammars** — each shell's document type is indexed: its root
   element, and whether it's a standard OASIS type or a specialization (and of
   what), read from the `class` attributes the modules declare.
6. **Test-parse each document type** — every shell is loaded with `xmllint`.

Warnings don't block a set. A package with nothing usable — no catalog, no
shells, nothing that loads — fails, with the reason shown in the list.

**Versions.** Each upload is a version. The version apps use moves only when
a new one processes successfully, so a bad upload never breaks validation;
an earlier version can be restored. A set can't be deleted while it's the
organization default or an agent uses it.

**Which set applies.** An agent's own choice (the **DTD Set** field in the
agent editor), else the organization default, else the built-in OASIS set —
skipping any that has no usable version. Host apps get the right validator
for a job with:

```python
from hop_core.dtd_sets import validator_for

validator = validator_for(db, organization_id, agent_id=agent.id)
valid, errors = validator.validate_with_dtd(content)
```

Content whose DOCTYPE names a public ID in the set is validated against that
exact shell; otherwise the shell for its root element is used.

**Storage.** Zips are stored in the database and unpacked on demand into a
local cache (`HOP_DTD_CACHE_DIR`, default under the system temp directory), so
nothing new needs a volume, and a restart or another replica only costs an
unzip. Processing runs in the process that received the upload; one
interrupted by a restart is marked failed at the next startup.

## API reference

All routes are prefixed with `/api/v1` by default (configurable via `API_PREFIX`).

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/auth/register` | — | Create account (+ org) |
| `POST` | `/auth/login` | — | Login, returns tokens |
| `POST` | `/auth/logout` | — | Clear auth cookies |
| `POST` | `/auth/refresh` | — | Refresh access token |
| `POST` | `/auth/forgot-password` | — | Send reset email |
| `POST` | `/auth/reset-password` | — | Reset with token |
| `GET` | `/auth/sso/providers` | — | Enabled providers and the `sso_only` / `single_org_mode` flags |
| `POST` | `/auth/sso/google/token` | — | Exchange a Google ID token for a session |
| `GET` | `/auth/sso/microsoft` | — | Start the Microsoft sign-in redirect |
| `GET` | `/auth/sso/microsoft/callback` | — | Microsoft redirect target; completes sign-in |
| `GET` | `/account/me` | ✓ | Get profile |
| `PUT` | `/account/me` | ✓ | Update profile |
| `DELETE` | `/account/me` | ✓ | Delete account |
| `GET` | `/organizations` | ✓ | List user's orgs |
| `POST` | `/organizations` | ✓ | Create org |
| `GET` | `/organizations/current` | ✓ | Get active org |
| `PATCH` | `/organizations/current` | admin | Rename org |
| `POST` | `/organizations/switch/{id}` | ✓ | Switch active org |
| `GET` | `/organizations/current/members` | ✓ | List members |
| `PATCH` | `/organizations/members/{id}` | admin | Update member role |
| `DELETE` | `/organizations/members/{id}` | admin | Remove member |
| `POST` | `/organizations/invitations` | admin | Create invitation |
| `GET` | `/organizations/invitations` | admin | List pending invites |
| `DELETE` | `/organizations/invitations/{id}` | admin | Cancel invite |
| `POST` | `/organizations/invitations/accept/{token}` | ✓ | Accept invite (existing user) |
| `GET` | `/invitations/info/{token}` | — | Get invite details |
| `POST` | `/invitations/accept/{token}` | — | Accept invite (new user) |
| `GET` | `/credentials` | ✓ | List credentials |
| `POST` | `/credentials` | ✓ | Create credential |
| `GET` | `/credentials/{id}` | ✓ | Get credential |
| `PUT` | `/credentials/{id}` | ✓ | Update credential |
| `GET` | `/credentials/types` | ✓ | Registered credential types and their fields |
| `POST` | `/credentials/{id}/test` | ✓ | Test that a credential reaches its service |
| `DELETE` | `/credentials/{id}` | ✓ | Delete credential |
| `GET` | `/agents` | ✓ | List agents (summaries) |
| `POST` | `/agents` | ✓ | Create agent |
| `GET` | `/agents/ai-configurations` | ✓ | AI configurations an agent can select |
| `GET` | `/dtd-sets` | ✓ | DTD sets (built-in included), the organization default, the upload limit |
| `PUT` | `/dtd-sets/default` | admin | Set the organization default |
| `POST` | `/dtd-sets` | admin | Upload a set (multipart: `file`, `name`, `version`, `description`); 202, processed in the background |
| `GET` | `/dtd-sets/{id}` | ✓ | A set's warnings, document types, package, agents and versions |
| `POST` | `/dtd-sets/{id}/versions` | admin | Upload a new version |
| `GET` | `/dtd-sets/{id}/versions/{version_id}` | ✓ | A version's processing steps (what the upload dialog polls) |
| `POST` | `/dtd-sets/{id}/versions/{version_id}/restore` | admin | Make an earlier version current |
| `GET` | `/dtd-sets/{id}/versions/{version_id}/download` | ✓ | The uploaded zip |
| `DELETE` | `/dtd-sets/{id}` | admin | Delete a set nothing uses |
| `GET` | `/agents/heretto-connections` | ✓ | Heretto connections references can be read through |
| `POST` | `/agents/heretto/resolve` | ✓ | Check a Heretto file ID, URL or repository path and describe the file |
| `GET` | `/heretto/connections` | ✓ | The organization's Heretto connections |
| `GET` | `/heretto/{credential_id}/repositories` | ✓ | Every branch and repository the connection can see |
| `GET` | `/heretto/{credential_id}/repositories/{branch}/{repository}` | ✓ | A repository's `documents` folder |
| `GET` | `/heretto/{credential_id}/folders/{folder_id}` | ✓ | A folder's subfolders and files; `?ancestors=true` adds the folders above it |
| `POST` | `/heretto/{credential_id}/folders/resolve` | ✓ | The folder a typed path names (`{branch, repository, path}`), or with only `path`, a folder ID, URL or full repository path |
| `GET` | `/heretto/{credential_id}/folders/{folder_id}/search?q=` | ✓ | Files and folders whose names contain `q`, in the folder and below (bounded) |
| `GET` | `/heretto/{credential_id}/files/{file_id}` | ✓ | A file's title, location, type, status and dates |
| `POST` | `/heretto/{credential_id}/resolve` | ✓ | The file a pasted ID, URL or repository path names |
| `GET` | `/agents/{id}` | ✓ | Get agent with context files and memory |
| `PUT` | `/agents/{id}` | ✓ | Update agent (partial) |
| `DELETE` | `/agents/{id}` | ✓ | Delete agent |
| `PUT` | `/agents/{id}/memory` | ✓ | Replace feedback memory |
| `POST` | `/agents/{id}/memory` | ✓ | Append one piece of feedback |
| `POST` | `/agents/{id}/chat` | ✓ | Talk to an agent to test its behaviour |

---

## Development

```bash
# Install with dev dependencies
make install

# Run the test suite
make test

# Verbose test output
make test-v

# Run the demo app locally
make demo
```

Tests use an in-memory SQLite database and a session-scoped TestClient. No external services required.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
