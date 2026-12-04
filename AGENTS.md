# Building on hop-core

For agents (and people) starting a new application on hop-core, or auditing one
that already exists.

**Starting fresh: work through "Start here" below, in order.** It is the whole
wiring job — dependencies, settings, migrations, frontend — and following it
avoids every failure catalogued later in this document.

**Something already broken: skip to the numbered sections.** Each is a **check**
you can run, the **why**, and the **fix**, and each comes from a real failure in
a real hop-core app. Prefer running the check to assuming — most of these fail
silently, which is why they earned a section.

---

## Start here — wiring a new application

### Step 0 — Resolve the current release

Everything else derives from this, so do it first.

**Do not copy a version out of any document, including this one.** Look it up:

```bash
TAG=$(gh api repos/Heretto/hop-core/releases/latest --jq .tag_name)

# or, with no gh and no auth — hop-core is public:
TAG=$(curl -s https://api.github.com/repos/Heretto/hop-core/releases/latest \
      | grep -m1 '"tag_name"' | sed 's/.*: *"\(.*\)".*/\1/')

echo "$TAG"          # e.g. v0.1.2
VERSION="${TAG#v}"   # e.g. 0.1.2
```

Both dependencies come from that one value:

```bash
# Python
hop-core @ git+https://github.com/Heretto/hop-core.git@${TAG}

# npm — the asset name is the tag without its leading v
"@heretto/hop-ui": "https://github.com/Heretto/hop-core/releases/download/${TAG}/heretto-hop-ui-${VERSION}.tgz"
```

That second URL is safe to construct rather than look up. The release workflow
refuses to publish unless `ui/package.json`, `ui/package-lock.json`,
`pyproject.toml` and `hop_core.__version__` all equal the tag without its `v`,
so the asset name always follows the tag.

Pin the tag. Do not track `main`, and never point either dependency at a path on
disk — see §1 for why that keeps happening and what it breaks.

### Step 1 — Backend

```bash
pip install "hop-core[doctor] @ git+https://github.com/Heretto/hop-core.git@${TAG}"
```

Subclass the settings, create the app, and register your routers:

```python
# settings.py
from functools import lru_cache
from hop_core.config import HopCoreSettings

class AppSettings(HopCoreSettings):
    my_setting: str = "default"
    redis_url: str = ""        # override to optional if you do not use Redis

@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()
```

```python
# main.py
from hop_core.app_factory import create_hop_app
from settings import get_settings

app = create_hop_app(settings_factory=get_settings, extra_routers=[...])
```

Generate the settings that have no defaults — the app will not start without
them (§3), and `ENCRYPTION_KEY` cannot be rotated later without orphaning every
encrypted row:

```bash
for k in APP_SECRET_KEY JWT_SECRET_KEY ENCRYPTION_KEY; do
  echo "$k=$(openssl rand -hex 32)"
done >> .env
echo "DATABASE_URL=sqlite:///./data/app.db" >> .env
```

If you use Alembic, write `migrations/env.py` in this shape from the start.
Every line of it exists because its absence produces an error that looks like
something else (§6):

```python
import sys
from pathlib import Path
from sqlalchemy import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `import models` works from the CLI

from hop_core import db as hop_db
from hop_core.db import Base
import hop_core.models   # register hop-core's tables, or your foreign keys cannot resolve
import models            # register yours

OUR_TABLES = {                      # derive it; a hand-written list goes stale
    m.class_.__tablename__
    for m in Base.registry.mappers
    if m.class_.__module__ == models.__name__
} | {o.name for o in vars(models).values() if isinstance(o, Table)}

def include_object(obj, name, type_, reflected, compare_to):
    return name in OUR_TABLES if type_ == "table" else True

def engine():                       # the CLI has no app startup to init it
    try:
        return hop_db.get_engine()
    except RuntimeError:
        from settings import get_settings
        hop_db.init_engine(get_settings().database_url)
        return hop_db.get_engine()
```

Configure with `include_object=include_object`, `compare_type=True`, and
`render_as_batch=True` for SQLite.

### Step 2 — Frontend

Add the dependency from Step 0, then the design system, which is **one mixin**:

```scss
// src/styles.scss — the entire required global stylesheet
@use '@heretto/hop-ui/theme' as hop;

@include hop.hop-core-theme();
```

Load the fonts in `src/index.html` and put `class="mat-typography"` on `<body>` —
[`DESIGN-SYSTEM.md`](DESIGN-SYSTEM.md) §1 has the exact tags. The package does
not ship the fonts, and a missing Material Symbols renders every icon as its
ligature name (§2).

**If you will serve behind a Content-Security-Policy, set this now**, in
`angular.json` on the production configuration:

```jsonc
"optimization": { "styles": { "inlineCritical": false } }
```

Otherwise your stylesheet downloads with HTTP 200 and is never applied. It is
the least obvious failure in this document (§4).

For components, services, guards and tokens, use
[`DESIGN-SYSTEM.md`](DESIGN-SYSTEM.md) rather than reading `ui/src`.

### Step 3 — Prove it works

```bash
hop-doctor                    # audits everything above; exits 1 on failures
```

Then check the running stack, not just the build (§8):

```bash
curl -s localhost:PORT/api/health                 # your app defines this; hop-core does not
curl -s -o /dev/null -w '%{http_code}\n' "localhost:PORT/api/v1/YOUR_COLLECTION/"
```

`401` there is success: every application route requires authentication, and the
trailing slash is required (§5). Read the browser console before concluding
anything about missing styles or icons.

### Step 4 — Leave notes for the next agent

**Do not skip this.** This document lives in the hop-core repository, so nothing
loads it inside the project you just built. Claude Code reads `CLAUDE.md` from
the repository it is working in; `AGENTS.md` is the equivalent convention several
other agent tools look for. Neither reaches across repositories. An agent opening
your project later starts with no idea it is a hop-core app.

You are the only one who knows what you just discovered, so write it down now.

Create `AGENTS.md` in the project root, and make `CLAUDE.md` a symlink to it so
one file serves every tool:

```bash
ln -s AGENTS.md CLAUDE.md      # or copy it, if symlinks are awkward in your CI
```

Keep it short and **link** to hop-core's documents rather than copying them —
copied guidance drifts, and a stale copy is worse than a link:

```markdown
# PROJECT_NAME — agent notes

Built on [hop-core](https://github.com/Heretto/hop-core), pinned at TAG.

## Before changing anything

Run `hop-doctor` (installed with hop-core). It audits this project's hop-core
integration and exits non-zero on real problems.

## hop-core references — a different repository, not loaded here

- Integration rules, failure modes, upgrade steps: hop-core `AGENTS.md`
- Design system, components, tokens, app skeleton: hop-core `DESIGN-SYSTEM.md`

Read those instead of inferring from this project's code. Do not copy them here.

## What is specific to this project

- Settings: WHERE THE ENV FILE LIVES, and how the required secrets are supplied
- Start the stack: THE COMMAND
- ANYTHING YOU HAD TO WORK OUT THE HARD WAY — a non-obvious port, a proxy, a
  CSP, whether the app can run more than one replica

## Upgrading hop-core

Resolve the current release (hop-core `AGENTS.md`, Step 0), bump the Python
requirement and the `@heretto/hop-ui` asset URL **together**, regenerate the
npm lock, rebuild, then re-run `hop-doctor`.
```

Record the pinned tag as a fact, not an instruction to use it forever: the next
agent needs to know what this project is on today, and Step 0 tells it how to
find what is current.

---

## Run the checks automatically

Installing hop-core provides `hop-doctor`, which audits a project against
sections 1–4 and 6 of this document, and against Step 4:

```bash
hop-doctor              # human-readable report; exits 1 on failures
hop-doctor --json       # structured findings, for agents and CI
hop-doctor --strict     # also exit 1 on warnings
```

It reports `FAIL` only when the repository proves something is broken, `WARN`
when configuration could legitimately come from elsewhere (host environment,
ingress, a secret manager), and `SKIP` when a thing is absent or undeterminable.
It never prints secret values. The compose check needs PyYAML and skips itself
without it — `pip install "hop-core[doctor]"` enables it.

`hop-doctor` catches the mechanical mistakes. The judgement calls in sections 5,
7 and 8 still need reading.

> Note for maintainers of this repo: `demo/` consumes the UI library **from
> source** via a tsconfig alias, so nothing here exercises the published
> package. Packaging regressions therefore survive releases — the theme
> stylesheets were missing from `@heretto/hop-ui` for its entire first release
> without any test noticing. When changing packaging, verify against the built
> tarball, not the demo.

---

## 1. Dependencies: never reference hop-core by filesystem path

**Check**

```bash
grep -rn "file://\|file:\.\.\|hop-core/ui/dist" requirements.txt package.json 2>/dev/null
grep -rn "hop-core/ui/src" --include="*.scss" --include="*.ts" . 2>/dev/null
```

Both must return nothing.

**Why.** A path like `hop-core @ file:///Users/someone/hop-core` or
`"@heretto/hop-ui": "file:../../hop-core/ui/dist/..."` works only on the machine
that wrote it. It breaks on every other checkout, and it can *never* work inside
a Docker build, because the path lies outside the build context. This is the
single most common way a hop-core app becomes unbuildable, and it is usually
invisible until someone else clones the repo.

**Fix.** Consume both packages as versioned artifacts. Get the tag from
[Step 0](#step-0--resolve-the-current-release) rather than from the illustration
below — `v0.1.2` here shows the shape, and will be out of date the moment
another release lands.

```bash
# requirements.txt — pin to a release tag, not a branch
hop-core @ git+https://github.com/Heretto/hop-core.git@v0.1.4
```

```jsonc
// package.json — the packaged tarball attached to the release
"@heretto/hop-ui": "https://github.com/Heretto/hop-core/releases/download/v0.1.4/heretto-hop-ui-0.1.4.tgz"
```

Pin to a tag rather than `main` so builds are reproducible. The Python install
needs `git` and network access available in the build image.

**Two traps specific to the npm package:**

- **npm cannot install from a subdirectory of a git repo.** The neat
  `git+https://…@tag` form that works for pip does not work for `@heretto/hop-ui`,
  because the package lives in `ui/`. Use the release asset URL.
- **The auto-generated source archive is not installable.** Every GitHub release
  shows a `vX.Y.Z.tar.gz` that GitHub creates automatically. It is *not* an npm
  package: its root directory is `hop-core-X.Y.Z/` rather than `package/`, and it
  contains no build output. `npm install` against it fails with
  `ENOENT: Could not read package.json`. Use the `heretto-hop-ui-*.tgz` asset,
  which CI builds from the tagged source.

Asset names follow the tag: tag `vX.Y.Z` produces `heretto-hop-ui-X.Y.Z.tgz`.
The release workflow fails the build if `ui/package.json` and the tag disagree,
so the URL is always predictable.

---

## 2. The theme comes from the package; the icon font does not

**Check**

```bash
grep -n "@use" src/styles.scss        # expect '@heretto/hop-ui/theme'
grep -c "Material+Symbols" src/index.html   # expect 1, or a self-hosted @font-face
```

**Why.** The theme mixin is the entire design system — nothing renders without
it. Importing it through a relative path into this repo's `ui/src/` only resolves
when hop-core happens to sit at one exact location on disk.

Separately, the theme points `mat-icon` at `'Material Symbols Rounded'` but the
package **does not ship that font**. Every consuming app must load it, and must
allow its source in any Content-Security-Policy. If the font is missing, icons
silently render as their ligature *name* — a button shows the text
`play_arrow` instead of a play glyph.

**Fix.**

```scss
// src/styles.scss — requires @heretto/hop-ui >= 0.1.1
@use '@heretto/hop-ui/theme' as hop;

@include hop.hop-core-theme();
```

This resolves from `node_modules` with no `angular.json` or `includePaths`
changes. Load the font per §2 of [`DESIGN-SYSTEM.md`](DESIGN-SYSTEM.md), and if
your deployment is offline, air-gapped, or behind restrictive egress, self-host
it instead of relying on Google Fonts at runtime.

---

## 3. Required settings have no defaults

**Check**

```bash
python -c "from settings import get_settings; get_settings()"
```

A missing value raises a Pydantic validation error naming the field.

**Why.** `HopCoreSettings` declares these with **no default**, so the app cannot
start without them:

| Setting | Notes |
|---|---|
| `APP_SECRET_KEY` | 32+ characters, generated |
| `JWT_SECRET_KEY` | 32+ characters, generated; distinct from the above |
| `ENCRYPTION_KEY` | minimum 16 characters |

**`create_hop_app` checks them.** With `APP_ENV=production`, a signing secret
(`APP_SECRET_KEY`, `JWT_SECRET_KEY`) that is shorter than 32 characters or looks
copied from an example (`CHANGE_ME`, `change-me-…`, `your-secret…`) stops the
app from starting, with every problem listed at once — anyone who has read the
example file could otherwise forge sessions. A placeholder `ENCRYPTION_KEY` is
only a warning, because replacing it makes stored credentials unreadable (below).
Production also warns when `COOKIE_SECURE` is false or `APP_DEBUG` is on.
Outside production all of these are warnings.
| `DATABASE_URL` | SQLAlchemy URL |
| `REDIS_URL` | required by `HopCoreSettings`; override it to optional in your subclass if you do not use Redis |

**`ENCRYPTION_KEY` is not rotatable.** It derives the Fernet key that encrypts
stored credentials. Change or lose it and every existing encrypted row becomes
unreadable. Back it up somewhere recoverable, keep it out of version control,
and never let a setup script regenerate one that already exists.

**Fix.** Generate secrets per environment (`openssl rand -hex 32`) and fail loudly
when they are absent rather than defaulting. In Docker Compose, guard them so the
failure happens at compose time with a readable message:

```yaml
environment:
  - APP_SECRET_KEY=${APP_SECRET_KEY:?not set — see .env.example}
```

Beware of having **two** `.env` files — one for local runs (read relative to the
backend's working directory) and one at the repo root for Compose. Document which
is which, or they drift.

---

## 4. Angular production builds vs. a strict CSP — the silent one

**Check** — after a production build, inspect the emitted HTML:

```bash
grep -o 'onload="[^"]*"' dist/*/index.html
grep -o 'media="print"' dist/*/index.html
```

If either matches **and** your CSP lacks `'unsafe-inline'` for scripts, your
stylesheet is not being applied.

**Why.** Angular's production default `optimization.styles.inlineCritical`
inlines above-the-fold CSS into a `<style>` block and loads the real stylesheet
inert:

```html
<link rel="stylesheet" href="styles-*.css" media="print" onload="this.media='all'">
```

`media="print"` means it does not apply until that inline `onload` handler flips
it. A CSP of `default-src 'self'` with no `script-src` blocks inline event
handlers, so the handler never runs and **the stylesheet never activates**. It
downloads with HTTP 200 and is silently ignored.

Only the inlined critical subset applies. That subset does not include the
`mat-icon` font-family rule, so the most visible symptom is icons rendering as
ligature text — which sends you hunting for a font problem that does not exist.
Material and `hop-*` component styles are also quietly wrong.

**Fix** — in `angular.json`, on the production configuration:

```jsonc
"optimization": {
  "scripts": true,
  "fonts": true,
  "styles": { "minify": true, "inlineCritical": false }
}
```

Do **not** instead add `'unsafe-inline'` to `script-src`. That trades a real XSS
protection for a rendering bug.

---

## 5. API surface conventions

**Check**

```bash
curl -s -o /dev/null -w "%{http_code}\n" "localhost:PORT/api/v1/YOUR_COLLECTION/"   # 401 when unauthenticated
curl -s localhost:PORT/openapi.json | python -c "import json,sys; print(*sorted(json.load(sys.stdin)['paths']),sep='\n')"
```

`/openapi.json`, `/docs` and `/redoc` are served everywhere except
`APP_ENV=production`, where they return 404 unless `ENABLE_API_DOCS=true`. Run
these checks against a development instance.

**Why.** Three things surprise people:

- Routes live under **`api_prefix`**, default `/api/v1` — not `/api`.
- **Collection routes require a trailing slash.** `/api/v1/things/` is correct;
  `/api/v1/things` returns 404. This looks exactly like a missing route.
- **Every application route requires authentication.** Unauthenticated requests
  get `401 {"detail":"Not authenticated"}`, which is correct behaviour, not a
  misconfiguration. Any unauthenticated health endpoint must be defined outside
  the prefix by your app; hop-core does not provide one.
- **A 422 carries only `type`, `loc` and `msg` per error.** hop-core replaces
  FastAPI's validation handler, whose `input` (and `ctx`) echo the submitted
  body — passwords and tokens included. Read the field from `loc`; don't add
  your own handler that puts `input` back.

**Fix.** Read the live surface from `/openapi.json`, or browse `/docs`, on a
development instance (they are off in production). Generated
docs cannot go stale; a hand-maintained endpoint list in a README always does.

---

## 6. Migrations see hop-core's tables

**Check**

```bash
grep -n "include_object\|OUR_TABLES\|target_metadata" migrations/env.py
```

**Why.** Your models and hop-core's share one declarative `Base`, so
`target_metadata` covers `users`, `organizations`, `organization_members`,
`organization_invitations`, `credentials`, `agents`, `agent_context_files`,
`agent_references`, `url_access_logs`, `dtd_sets`, `dtd_set_versions` and
`agent_dtd_sets` as well as your own. Unfiltered,
`alembic revision --autogenerate` writes migrations against hop-core's schema —
measured on a real app, thirteen spurious `modify_type` operations, because
hop-core's UUID columns reflect out of SQLite as `NUMERIC`. Those migrations
rewrite tables your app does not own.

The usual fix is an `include_object` filter naming your own tables, which
introduces its own trap: **the filter has to be updated when you add a table.**
A table missing from the list is excluded from the comparison altogether. It is
not dropped — it becomes invisible, so changes to it never reach a migration and
the schema drifts unnoticed. That is quieter than a bad migration, and worse for
being quiet.

Three further things make alembic unusable from the command line until fixed,
all of which look like unrelated errors:

- Nothing puts your backend directory on `sys.path`. Uvicorn supplies it through
  the working directory; the CLI does not, so `import models` in `env.py` fails
  with `ModuleNotFoundError`.
- hop-core initialises its engine during application startup, which the CLI has
  none of, so `get_engine()` raises `Database engine not initialized`.
- If you do not `import hop_core.models` in `env.py`, hop-core's tables are absent
  from the metadata your foreign keys point at, and autogenerate dies on
  `NoReferencedTableError`.

**Fix.** Derive the filter from your models module rather than hand-listing it,
so a new table cannot be forgotten. Insert the backend directory on `sys.path`
from `env.py`'s own `__file__`, initialise hop-core's engine when nothing else
has, and import `hop_core.models` so foreign keys resolve. Use
`render_as_batch=True` for SQLite, which cannot `ALTER TABLE` in place. Note that
`alembic revision` also needs a `script.py.mako` template, so a project without
one writes revisions by hand regardless.

---

## 7. Runtime constraints

- **Python 3.11+.**
- **DITA DTD validation needs `xmllint` from libxml2 ≤ 2.10 or ≥ 2.12.** 2.11 caps
  entity expansion below what the DITA grammar needs and cannot raise the cap, so
  `DitaValidator` silently falls back to structural checks there (it logs a
  warning). Check with `xmllint --version`: `libxml version 211xx` is the bad
  band. Debian bookworm (2.9) and current Debian/Alpine (2.12+) are fine.
- **Angular 22 and Node ≥ 22.22.3 or ≥ 24.15** for the frontend.
  `@heretto/hop-ui` peers on `^22`, so an app on an older Angular fails to
  install it, and the Angular 22 CLI refuses older Node.
- **Zoneless needs `@heretto/hop-ui` 0.1.9 or later.** From 0.1.9 every
  component calls `ChangeDetectorRef.markForCheck()` after HTTP callbacks, so it
  works with or without Zone.js — including the zoneless default of apps
  generated by the Angular 21+ CLI. Before 0.1.9, state set in those callbacks
  never renders in a zoneless app (a failed login leaves the spinner running and
  shows no error); on an older version keep `provideZoneChangeDetection()` and
  the `zone.js` polyfill, or upgrade. `hop-doctor` checks this
  (`frontend.zoneless`).
- **Single backend replica** if you schedule work with an in-process scheduler
  such as APScheduler. There is no distributed lock, so every replica fires every
  job. Scale vertically, or move to a shared job store first.
- **SQLite is stateful.** On Kubernetes that means a `StatefulSet` with a
  `PersistentVolumeClaim`, not a rolling `Deployment`.

---

## 8. Verify the deployment, not the build

A green build is not a working app. These checks catch the failures that look
like success:

```bash
# The container is running the code you just wrote — compose does NOT rebuild
# on source change, and a stale build context can report COPY as CACHED even
# when files changed.
docker compose exec SERVICE grep -n "a string you just added" /app/main.py
docker compose build --no-cache SERVICE     # when the above disagrees

# The stylesheet is actually applied (see §4)
curl -s localhost:PORT/ | grep -o 'media="print"'

# Health reports the truth. Probe the database with text("SELECT 1"), not a raw
# string — SQLAlchemy 2.0 rejects the latter, and a bare `except` turns that
# into a permanent, unexplained "degraded".
curl -s localhost:PORT/api/health
```

Read the browser console before concluding anything about missing styles, fonts,
or icons. A CSP violation there names the blocked resource directly and will save
you from diagnosing the wrong layer entirely.

---

## 9. Backticks inside Angular component CSS comments

**Why.** Angular component styles are usually written as a template literal:

```ts
styles: [`
  /* your CSS here */
`]
```

A backtick inside a CSS comment — e.g. `` /* use `no-pad` here */ `` — terminates
that template literal early. The compiler reports the breakage as a cascade of
unrelated TypeScript errors on the lines that follow (typically six to ten errors
with no obvious connection to the real cause).

**Fix.** Never use backtick characters inside CSS comments in a `styles` template
literal. Reword the comment, use single or double quotes, or escape the backtick
as `` \` `` if you must keep it.

---

## 10. Showing rendered DITA

**Check**

```bash
grep -rn 'innerHTML' src/ | grep -i dita          # should be empty — use <hop-dita-content>
curl -s localhost:PORT/openapi.json | grep -c '/dita/render'   # 1 if the frontend sends raw DITA
```

**Why.** `hop_core.dita.DitaRenderer` output depends on `id` attributes:
in-topic cross-references (`#topic__elem`), footnote callouts and each topic's
`aria-labelledby`. Angular's `[innerHTML]` sanitizer strips `id`, so those links
silently go nowhere — and a bare `#fragment` link resolves against
`<base href>`, navigating the app to its root. The content styles also only
apply under `.hop-dita`.

`<hop-dita-content [dita]>` posts to `/dita/render`, which is **not mounted by
default** — without it every render is a 404 shown as "This topic could not be
rendered."

**Fix.** Render with `<hop-dita-content [html]="topic.html">` (it sanitizes with
a DITA-aware allowlist and handles fragment links). If the browser sends raw
DITA, pass `include_dita_router=True` to `create_hop_app()` and install the
`hop-core[dita]` extra. Render server-side instead when content references
other files or keys: only the backend can supply `DitaRenderer(loader=...,
keys=keys_from_map(...))`, and the route reports unresolved references in
`warnings` rather than failing.

---

## 11. SSO-only deployments

**`SSO_ONLY=true` is the preferred way to run an app in production.** Sign-in,
password policy and offboarding then live with the organization's identity
provider rather than in each app. Use password accounts for local development
and for deployments with no provider available. `demo/backend/.env.example`
lists every setting involved.

**Check**

```bash
grep -n "SSO_ONLY\|GOOGLE_OAUTH_CLIENT_ID\|MICROSOFT_OAUTH\|OAUTH_REDIRECT_BASE_URL" .env
curl -s https://<app>/api/v1/auth/sso/providers       # sso_only: true, at least one provider: true
```

**Why.** `SSO_ONLY=true` makes the identity provider the only way in. The
backend refuses (403) every endpoint that authenticates with or sets a password:
register, login, forgot/reset password, both password-based invitation
acceptance routes, and password or email changes on `PUT /account/me`. The
hop-ui login, invitation and account pages read the flag from
`/auth/sso/providers` and show only the SSO path.

- **No provider configured means nobody can sign in.** The login page then says
  so instead of showing a form. Configure Google (`GOOGLE_OAUTH_CLIENT_ID`, with
  the frontend origin under *Authorized JavaScript origins*) and/or Microsoft
  (`MICROSOFT_OAUTH_CLIENT_ID`, `MICROSOFT_OAUTH_CLIENT_SECRET`, redirect URI
  `{OAUTH_REDIRECT_BASE_URL}/api/v1/auth/sso/microsoft/callback`).
- **Existing password users move over by signing in with SSO** under the same
  email: the account is linked, not duplicated. That includes administrators —
  check each one has a matching identity at the provider before turning the
  flag on.
- **Open password sessions end at their next refresh** (within an access-token
  lifetime, 15 minutes by default) for any account that has never signed in
  through SSO.
- **Invitations are accepted after SSO sign-in.** The invite page sends the
  invitee through the provider and back, then calls the authenticated
  `POST /organizations/invitations/accept/{token}`, which requires the signed-in
  email to match the invitation. A first-time SSO sign-in with pending
  invitations joins the organizations that invited that address (the newest
  becomes current) instead of creating one of its own; without invitations it
  still creates the user's own organization unless `SINGLE_ORG_MODE` is on.
  Coming back to the invite page after that is fine: accepting an invitation
  you have already used takes you to its organization. `ALLOWED_EMAIL_DOMAINS`
  applies to invitees too. Joining on sign-in trusts the provider's email
  address, so set `MICROSOFT_OAUTH_TENANT_ID` (below).

**Invited users get no organization of their own.** Password registration for
an address with a pending invitation is refused (409, naming the inviting
organization) rather than creating an extra organization the user would then
sign in to: they join through the invitation link, whose token proves the
address is theirs. Accepting any invitation makes that organization the user's
current one, and signing in (password, SSO or refresh) issues a token for the
current organization while the user is still a member of it — see
`hop_core.core.org_context`.

**Set `MICROSOFT_OAUTH_TENANT_ID`.** The default, `common`, accepts any Microsoft
account. When a token carries no `email` claim the callback falls back to
`preferred_username`, which is not a verified address in a multi-tenant sign-in,
and accounts are matched by email — so with `common`, someone could sign in as
an existing user. Use your own tenant ID, and `ALLOWED_EMAIL_DOMAINS` to limit
sign-ups.

**Fix.** Configure a provider, set `SSO_ONLY=true` and your tenant ID, then sign
in through SSO on the deployed app as an existing admin before telling anyone
else.

## 12. DTD sets

Organizations can upload their own DITA grammar (README, "DTD sets"). It is
opt-in: `create_hop_app(include_dtd_sets_router=True)`.

**Check**

```bash
python -c "import lxml; print('dita extra ok')"
xmllint --version 2>&1 | head -1            # libxml2 <= 2.10 or >= 2.12; 2.11 cannot load DITA grammars
grep -rn "dtd-sets/:dtdSetId\|HOP_ROUTES" src/app/   # the detail page is routed
curl -s -o /dev/null -w '%{http_code}\n' https://<app>/api/v1/dtd-sets   # 401 means mounted; 404 means not
```

**Why, item by item.**

- **The `dita` extra and `xmllint`.** Uploads are unpacked, indexed and
  test-parsed on the server. Without `xmllint` a set still processes, with a
  warning that its document types weren't test-parsed, and validation falls
  back to structural checks.
- **Route the detail page.** Apps using `HOP_ROUTES` get
  `admin/dtd-sets/:dtdSetId`. Apps with their own routes must add it next to
  `admin` (DESIGN-SYSTEM.md skeleton) — otherwise opening a set lands on the
  wildcard redirect.
- **Raise the proxy's body limit.** Uploads go up to `DTD_UPLOAD_MAX_MB`
  (default 50). nginx's `client_max_body_size` defaults to 1 MB, so a real
  package fails with a 413 from the proxy before the app sees it. Set the
  proxy's limit at least as high as `DTD_UPLOAD_MAX_MB`.
- **Validate with the organization's grammar.** Code that validates DITA for
  an agent or organization should get its validator from
  `hop_core.dtd_sets.validator_for(db, organization_id, agent_id)` rather than
  constructing `DitaValidator()`, which always uses the built-in OASIS set.
- **Processing is in-process.** It runs as a background task in the worker
  that received the upload, typically a few seconds. A worker restart
  mid-upload leaves the version failed (marked at the next startup); upload it
  again. Archives live in the database, unpacked into `HOP_DTD_CACHE_DIR`
  (default: the system temp dir) — that directory needs no volume, just write
  access.

**Fix.** Install the extra and a supported `xmllint`, mount the router, route
the detail page, and match the proxy's body limit — then upload a package on
the deployed app and check that it reaches **Ready**.

---

## 13. Production deployments behind a reverse proxy / HTTPS

hop-core apps must run behind a TLS-terminating reverse proxy in production —
the backend does not terminate TLS itself. Three hop-core settings and several
proxy-side decisions have to agree for auth, SSO, CORS, and HSTS to work
correctly.

**Check**

```bash
# Cookies carry the Secure flag in production
curl -si https://<app>/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"x","password":"x"}' \
  | grep -i "set-cookie"           # expect "Secure" in every Set-Cookie line

# HSTS header is present (only emitted when COOKIE_SECURE=true)
curl -si https://<app>/api/health | grep -i "strict-transport"

# Public URLs are HTTPS
grep -E "FRONTEND_BASE_URL|OAUTH_REDIRECT_BASE_URL|CORS_ORIGINS" .env
# All values must start with https:// in production

# Rate limits are per client, not per proxy: after exhausting the login limit
# from one machine (31 quick failed logins), another machine still gets 401,
# not 429.

# Proxy forwards required headers (nginx example — adapt for your proxy)
grep -n "proxy_set_header\|X-Forwarded\|client_max_body_size" /etc/nginx/sites-enabled/<app>
```

**Why.**

- **`COOKIE_SECURE`** — `cookie_secure: bool = False` is the default because
  `localhost` does not use HTTPS. Set `COOKIE_SECURE=true` in every production
  environment. When false, auth cookies have no `Secure` flag, so browsers send
  them over HTTP as well as HTTPS. `SecurityHeadersMiddleware` also gates its
  `Strict-Transport-Security` header on this flag — without it, HSTS is never
  sent.

- **`FRONTEND_BASE_URL`** — used in password-reset and invitation emails. If it
  defaults to `http://localhost:4200`, every link in a production email is broken.

- **`OAUTH_REDIRECT_BASE_URL`** — the OAuth provider sends the user back to
  `{OAUTH_REDIRECT_BASE_URL}/api/v1/auth/sso/<provider>/callback`. If this is
  wrong or uses `http://`, the callback either fails CSRF validation or is
  rejected by the provider, which registers the redirect URI in its console.

- **`CORS_ORIGINS`** — must include the production `https://` origin. The
  default (`http://localhost:4200`) blocks every browser request in production.

- **Proxy header forwarding** — the app runs HTTP internally. Without `Host`
  and `X-Forwarded-Proto: https` forwarded by the proxy, any code that
  constructs an absolute URL (including OAuth state validation) sees `http://`
  and may build wrong or mismatched redirect URLs.

- **`TRUSTED_PROXIES` and `X-Forwarded-For`** — rate limits (login, sign-up,
  password reset, credential tests) count per client address. Behind a proxy
  the TCP peer is the proxy, so hop-core takes the client from
  `X-Forwarded-For`, but only when the peer is in `TRUSTED_PROXIES` (default:
  loopback and the private ranges), and reads it **from the right**, skipping
  trusted hops — the leftmost entry is whatever the client wrote. The proxy
  must **append** to the header (nginx's `$proxy_add_x_forwarded_for`) or
  overwrite it, never pass a client's value through alone. If the proxy sits
  on a public address, add it to `TRUSTED_PROXIES`; if nothing sits in front of
  the app, set `TRUSTED_PROXIES=` so a client on a private network can't choose
  its own key. Get this wrong and one client can lock everyone out of login.

- **Proxy body limit** — nginx's `client_max_body_size` defaults to 1 MB; DTD
  uploads go up to `DTD_UPLOAD_MAX_MB` (default 50). Set the proxy's limit at
  least as high, or uploads fail with a 413 before the app sees the request.

**Fix.** Required settings for a production deployment:

```bash
COOKIE_SECURE=true
FRONTEND_BASE_URL=https://<app-domain>
OAUTH_REDIRECT_BASE_URL=https://<app-domain>   # only if using SSO
CORS_ORIGINS=https://<app-domain>
```

Minimum nginx proxy block:

```nginx
server {
    listen 443 ssl;
    server_name <app-domain>;

    client_max_body_size 51M;    # >= DTD_UPLOAD_MAX_MB + 1

    location / {
        proxy_pass         http://backend:8000;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto https;
    }
}
```

Caddy handles these headers automatically; Traefik does too with its standard
entrypoints. If your ingress adds its own `Content-Security-Policy` header,
verify it does not conflict with §4 — a proxy-layer CSP and a missing
`inlineCritical: false` produce the same invisible-stylesheet symptom.
