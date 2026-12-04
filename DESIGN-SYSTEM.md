# hop-core Design System — Complete Reference

> **Audience:** humans and AI coding agents building an app on hop-core.
> This file is intentionally **self-contained**: every token, component, API
> signature, and rule needed to build a correctly-styled hop-core app is
> inlined here. You should not need to scan the repository. When this document
> and the source disagree, trust the source under `ui/src/lib/theme/` and
> `ui/src/public-api.ts` — and update this file.

The design system is a **CSS-variable token layer + Angular Material (M3)
overrides**, not a bespoke component library. Angular Material remains the
component substrate; one SCSS mixin themes everything. Consistency comes from
the tokens; custom interactions never have to fight the system.

- **Stack:** Angular 22 · Angular Material 22 · Angular CDK 22 (zoneless-safe from hop-ui 0.1.9)
- **Library:** `@heretto/hop-ui` (source at `ui/`, entry `ui/src/public-api.ts`)
- **Brand:** navy `#011627` primary · teal `#79ECDD` accent · magenta `#AD4780` tertiary · gold `#F7D48E` warning

---

## 1. Integration (three steps)

### Step 1 — Install the library

```jsonc
// package.json — the packaged tarball attached to a hop-core release
"@heretto/hop-ui": "https://github.com/Heretto/hop-core/releases/download/v0.1.2/heretto-hop-ui-0.1.2.tgz"
```

Pin to a release tag so builds are reproducible. Asset names follow the tag:
`vX.Y.Z` produces `heretto-hop-ui-X.Y.Z.tgz`.

Two traps worth knowing:

- **npm cannot install from a subdirectory of a git repo**, so there is no
  `git+https://…` form for this package — it lives in `ui/`. Use the asset URL.
- **The `vX.Y.Z.tar.gz` that GitHub attaches to every release is not an npm
  package.** Its root is `hop-core-X.Y.Z/` rather than `package/` and it carries
  no build output; `npm install` fails with `ENOENT: Could not read package.json`.
  Use `heretto-hop-ui-*.tgz`.

<details>
<summary>Consuming from source (inside this repo only)</summary>

`demo/` resolves the library from source through a tsconfig alias, so demo builds
compile the library and give the fastest full check:

```jsonc
// tsconfig.json
{
  "compilerOptions": {
    "paths": { "@heretto/hop-ui": ["path/to/hop-core/ui/src/public-api"] }
  }
}
```

Do **not** use this in a consuming application. A path reaching outside the
project works only on one machine and can never resolve inside a Docker build.
It also bypasses the packaged artifact entirely, so packaging regressions go
undetected.

</details>

### Step 2 — Fonts in `src/index.html` `<head>`

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#ffffff">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,100..900;1,14..32,100..900&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,300..500,0..1,0&display=block" rel="stylesheet">
```

Put `class="mat-typography"` on `<body>`.

**The package does not ship these fonts — loading them is the application's job**,
and Material Symbols is load-bearing rather than cosmetic. The theme points
`mat-icon` at it, so if it never loads, every icon renders its ligature *name*:
a button reads `play_arrow` instead of showing a play glyph.

Two consequences:

- **Allow both hosts in your CSP**: `fonts.googleapis.com` under `style-src`,
  `fonts.gstatic.com` under `font-src`.
- **Consider self-hosting for restricted deployments.** Google's variable icon
  font is ~3 MB, and browser font-blocking settings or egress rules can prevent
  it loading at all. A static instance pinned to the values the theme requests
  (`FILL` 0, `wght` 300, `opsz` 24) is ~478 KB, renders identically, and keeps all
  glyphs — so dynamically chosen icon names still resolve.

### Step 3 — One mixin in the global stylesheet

```scss
// src/styles.scss — this is the ENTIRE required global stylesheet
@use '@heretto/hop-ui/theme' as hop;

@include hop.hop-core-theme();
```

Requires `@heretto/hop-ui` >= 0.1.1, which is the first release to ship the theme
stylesheets inside the package. It resolves from `node_modules` with no
`angular.json` or `stylePreprocessorOptions.includePaths` changes. Inside this
repo, `demo/` uses the source path `'path/to/hop-core/ui/src/lib/theme/index'`
instead — that form is for in-repo use only, per Step 1.

The mixin emits: all semantic CSS custom properties (section 2), the Material
M3 theme + `--mat-sys-*` bridge, a CSS reset, typography, all Material
component overrides (section 5), and the utility classes (section 7). Nothing
renders until the mixin is included.

### Step 4 — Form field appearance in `app.config.ts`

Angular Material's default form field style is **filled** (grey background). The
hop-ui theme styles only the **outlined** variant, so a bare `<mat-form-field>`
without an explicit `appearance` renders grey. Set the default once so every
field in the app uses `outline` automatically:

```typescript
import { provideHopUi } from '@heretto/hop-ui';

export const appConfig: ApplicationConfig = {
  providers: [
    // …your other providers…
    provideHopUi(),
  ],
};
```

`provideHopUi()` registers `MAT_FORM_FIELD_DEFAULT_OPTIONS` with
`{ appearance: 'outline' }`. If you prefer the raw Material token:

```typescript
import { MAT_FORM_FIELD_DEFAULT_OPTIONS } from '@angular/material/form-field';
// in providers:
{ provide: MAT_FORM_FIELD_DEFAULT_OPTIONS, useValue: { appearance: 'outline' } }
```

`hop-doctor` (check `frontend.form_field_appearance`) warns when bare
`<mat-form-field>` elements exist in the app's templates and this default is not
set.

> **If you serve the app with a Content-Security-Policy, check one more thing.**
> Angular's production build defaults to `optimization.styles.inlineCritical`,
> which loads your stylesheet inert (`media="print"`) and activates it with an
> inline `onload` handler. A CSP without `'unsafe-inline'` for scripts blocks
> that handler, so the stylesheet downloads with HTTP 200 and is never applied —
> the theme silently does not take effect, and icons render as their ligature
> names. Set `"inlineCritical": false` on the production configuration. See
> [`AGENTS.md`](AGENTS.md) §4.

---

## 2. Design tokens (CSS custom properties)

Consume tokens with `var(--token-name)`. **Never hard-code hex values in
components** — this is the golden rule. Values below are the light theme
(the active theme; a dark block ships inert, see section 10).

### Surfaces & backgrounds

| Token | Value | Use for |
|---|---|---|
| `--bg-primary` | `#ffffff` | Page background, header |
| `--bg-secondary` | `#f8f9fb` | App canvas below the header (sidebar + content) |
| `--bg-tertiary` | `#f1f3f6` | Subtle contrast panels |
| `--bg-elevated` | `#ffffff` | Menus, dialogs, popovers |
| `--bg-inverse` | `#15181e` | Tooltips, snackbars |
| `--bg-overlay` | `rgba(0,0,0,0.5)` | Modal scrim |
| `--surface-default` | `#ffffff` | Generic surface |
| `--surface-raised` | `#ffffff` | Raised surface |
| `--surface-sunken` | `#f1f3f6` | Inset wells, code-ish blocks |
| `--card-bg` | `#ffffff` | Card fill |
| `--sidebar-bg` | `#f8f9fb` | (Layout uses `--bg-secondary` in light mode) |
| `--header-bg` | `#ffffff` | Top bar fill |

### Text

| Token | Value | Use for |
|---|---|---|
| `--text-primary` | `#15181e` | Headings, body |
| `--text-secondary` | `#4d5560` | Supporting copy, labels |
| `--text-tertiary` | `#6c7280` | Hints, metadata, quiet table headers |
| `--text-disabled` | `#9ba1ac` | Disabled text |
| `--text-inverse` | `#ffffff` | Text on dark/inverse surfaces |
| `--text-link` | `#0f766e` | Links (teal-700 — AA on white) |
| `--text-link-hover` | `#115e59` | Link hover |

### Borders & focus

| Token | Value | Use for |
|---|---|---|
| `--border-default` | `#e4e7ec` | Hairline dividers, card borders |
| `--border-light` | `#f1f3f6` | Extra-quiet dividers (table rows) |
| `--border-strong` | `#d2d6dd` | Outlined buttons, unchecked controls |
| `--border-focus` | `#37d6c4` | Focused input outline |
| `--focus-ring` | `0 0 0 3px rgba(55,214,196,0.35)` | Box-shadow focus ring |

### Brand

| Token | Value | Use for |
|---|---|---|
| `--color-primary` | `#011627` (navy) | Filled buttons, primary emphasis, checked controls |
| `--color-primary-hover` | `#0d2947` | Hover on primary fills (lightens — base is near-black) |
| `--color-primary-bg` | `#eef2f6` | Soft navy tint (selected option bg) |
| `--color-primary-text` | `#0d2947` | Navy as text |
| `--color-accent` | `#16b9a8` (teal) | Highlights, active-tab underline, accent edges |
| `--color-accent-hover` | `#0d9488` | Accent hover |
| `--color-accent-bg` | `#effefb` | Soft teal tint (active nav highlight, selection) |
| `--color-accent-text` | `#0f766e` | Teal as text (AA on white — never use raw `#79ECDD` as text) |
| `--color-tertiary` | `#ad4780` (magenta) | Occasional accent |
| `--color-tertiary-bg` | `#fbf0f6` | Magenta tint |
| `--color-tertiary-text` | `#923a6b` | Magenta as text |

### Status

Every status has `--color-X` (icon/border grade), `--color-X-bg` (tint fill),
`--color-X-text` (AA text grade), and success/warning/error add `--color-X-border`.

| Family | color | bg | text | border |
|---|---|---|---|---|
| success | `#059669` | `#ecfdf5` | `#047857` | `#a7f3d0` |
| warning | `#c07f1c` | `#fefbf0` | `#714810` | `#fae5ad` |
| error | `#dc2626` | `#fef2f2` | `#b91c1c` | `#fecaca` |
| info | `#0d9488` | `#effefb` | `#0f766e` | — |

Status callout pattern (verified, AA-safe):

```html
<div class="callout success">…</div>
```
```scss
.callout.success {
  background: var(--color-success-bg);
  color: var(--color-success-text);
  border: 1px solid var(--color-success-border);
  border-radius: 8px;
}
```

### Interactive states, shadows, misc

| Token | Value |
|---|---|
| `--hover-overlay` | `rgba(0,0,0,0.04)` |
| `--active-overlay` | `rgba(0,0,0,0.08)` |
| `--shadow-xs` … `--shadow-xl` | Soft elevation ramp (avoid — this system prefers hairlines) |
| `--input-bg` / `--input-border` / `--input-border-focus` | `#ffffff` / `#d2d6dd` / `#37d6c4` |
| `--button-secondary-bg` / `--button-secondary-hover` | `#f1f3f6` / `#e4e7ec` |
| `--code-bg` / `--code-text` | `#f1f3f6` / `#b91c1c` (light-surface inline/block code) |
| `--code-panel-bg` / `--code-panel-text` / `--code-panel-border` | `#1e1e1e` / `#d4d4d4` / `rgba(255,255,255,0.1)` — theme-invariant dark surface for `.hop-code-panel` |
| `--hop-shimmer-tint` | (unset — defaults to `--color-accent-bg`) tint of the `.hop-shimmer` sweep |
| `--font-sans` | Inter stack |
| `--font-mono` | Roboto Mono stack |

### Layout & legacy aliases (`--hop-*`)

| Token | Value | Notes |
|---|---|---|
| `--hop-sidebar-width` | `250px` | Consumed by `HopMainLayoutComponent` — the open nav |
| `--hop-sidebar-rail-width` | `64px` | The collapsed nav (icons only) |
| `--hop-toolbar-height` | `64px` | Legacy; the top bar is 56px |
| `--hop-space-xs/sm/md/lg/xl` | `4/8/16/24/32px` | Spacing shorthand |
| `--hop-primary` → `var(--color-primary)` | | compat alias |
| `--hop-accent` → `var(--color-accent)` | | compat alias |
| `--hop-warn` → `var(--color-error)` | | compat alias |
| `--hop-gradient` | `linear-gradient(135deg, #011627 0%, #0f766e 100%)` | Auth-page backdrop (navy→teal) |
| `--hop-success-bg/-text`, `--hop-error-bg/-text` | → status tokens | used by `.hop-status-message` |

---

## 3. Typography

- **UI face:** Inter (variable), `font-feature-settings: 'cv05' 1, 'ss01' 1`, letter-spacing `-0.011em`
- **Mono:** Roboto Mono (code, IDs, hashes)
- **Root font-size: 15px** → rem-based body text lands ≈14px (tool-UI scale)
- Headings: weight 600, letter-spacing `-0.02em`, colored `--text-primary`
- `<p>` defaults to `--text-secondary`; links default to `--text-link`

| Element | Size |
|---|---|
| h1 | 2.25rem | h2 | 1.875rem |
| h3 | 1.5rem | h4 | 1.25rem |
| h5 | 1.125rem | h6 / body | 1rem |

All of this is applied globally by the mixin — write plain `<h1>`/`<p>`/`<a>`
and it's already correct.

---

## 4. Geometry: spacing, radii, breakpoints

These are **SCSS variables** (compile-time, in `ui/src/lib/theme/_variables.scss`);
in component styles prefer plain px values from these scales or the
`--hop-space-*` CSS vars.

- **Spacing scale (8px base):** 4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 64, 80, 96
- **Radii:** 4 (sm) · **8 (md — buttons, inputs, callouts)** · 12 (lg — cards) · 16 (xl) · 9999 (full — chips only)
- **Breakpoints:** 640 / **768 (mobile cutoff)** / 1024 / 1280 / 1536
- **Z-index:** dropdown 100 · sticky 200 · fixed 300 · modal 500 · popover 600 · tooltip 700 · toast 800

Geometry language: **8px radius rectangles, not pills** (chips are the only
fully-rounded element). **Hairline borders instead of drop shadows** — depth
comes from a surface step + 1px `--border-default` line. **Structural panels
are square-edged** — dividers between parts of the UI are straight lines.

---

## 5. What is already styled (do not restyle)

The mixin overrides all Material components. Defaults you get for free:

| Component | Styled as |
|---|---|
| Buttons | 8px radius, 36px tall, Inter medium. `mat-raised-button color="primary"` / `mat-flat-button color="primary"` = **navy fill, white label**. Outlined = hairline `--border-strong`, fills `--hover-overlay` on hover |
| Cards (`mat-card`) | `--card-bg` fill, 1px `--card-border`, 12px radius, **no shadow** |
| Form fields | Outlined only (requires `appearance: 'outline'` — call `provideHopUi()` once in `app.config.ts`; the filled style is unstyled and renders grey), 44px tall, 8px radius; 12px top margin (floating-label room), 10px between consecutive fields — **do not add your own field margins** |
| Tabs | **Left-aligned at natural width** (no stretch), teal underline on active, quiet inactive labels |
| Tables (`mat-table`) | Transparent bg, uppercase quiet headers (`--text-tertiary`), hairline row dividers, row hover overlay; the actively sorted header reads `--text-primary`. For a data table, prefer `hop-data-table` (section 8) over hand-written `mat-table` markup |
| Menus / selects / dialogs | `--bg-elevated` + hairline border; dialog 14px radius |
| Checkbox / slide-toggle / radio | Navy checked state, `--border-strong` unchecked |
| Chips | `--button-secondary-bg` fill, fully rounded |
| Icons | See section 6 |
| Sidenav / toolbar | Square corners (no M3 rounded drawer edges) |
| Scrollbars | 8px, tokenized thumb/track |
| Focus | 3px teal glow on `:focus-visible` — except Material text inputs/selects, whose outline + floating label are the focus affordance |
| Mobile ≤768px | Dialogs/menus capped to viewport, 44px touch targets, overflow guards |

If a Material widget looks wrong, fix the token or the theme override in
`ui/src/lib/theme/` — not with per-component CSS.

## 6. Icons

**Material Symbols Rounded, weight 300, FILL 0** (light, unfilled line style).
The theme re-points `<mat-icon>`'s default font at the Symbols face — use
ordinary ligature names and get line-style icons automatically:

```html
<mat-icon>settings</mat-icon>   <!-- renders outlined, weight 300 -->
```

Do not import the old Material Icons stylesheet. Do not set FILL 1. Icon boxes
are 24px (18px in dense contexts) — the theme handles metrics and clipping.

## 7. Utility classes & variants (emitted by the mixin)

| Class | Effect |
|---|---|
| `.text-primary/.text-secondary/.text-tertiary` | Text color tokens |
| `.text-success/.text-warning/.text-error` | Status text (AA grades) |
| `.bg-primary/.bg-secondary/.bg-surface` | Background tokens |
| `.hop-status-message` (+ `.success`/`.error`) | Inline status banner |
| `.hop-form-section` | Section spacing + heading treatment for forms |
| `.hop-form-actions` | Right-aligned action row (flex, gap) |
| `.hop-page` | Page container: fills the content area with a right gutter (see below) |
| `.loading-overlay` | Fixed full-viewport scrim with centered content |
| `.skip-link` | Accessibility skip-to-content link |
| `.hop-status-chip` (+ `-pending/-running/-completed/-failed`) | Lifecycle-state chips (see below) |
| `.hop-icon-badge` (+ color family) | Colored icon circle (see below) |
| `.hop-stat-card` / `.hop-stat-value` / `.hop-stat-label` | Dashboard metric card (see below) |
| `.hop-code-panel` | Dark VS Code-style code viewer, theme-invariant (see below) |
| `.hop-query-block` / `.hop-query-block-label` | Labeled monospace query display (see below) |
| `.hop-shimmer` | Animated running-state sweep (see below) |

### Page container

Put `.hop-page` on a page's outermost element. It fills the content area
rather than sitting centred in a fixed column, and adds a 32px gutter on the
right so nothing runs to the viewport edge — the layout already supplies
padding on the other three sides, and the gutter is dropped below 768px where
that padding is the whole budget.

```html
<div class="hop-page">…</div>
```

Adjust the gutter with `--hop-page-gutter-right`, per page or globally:

```scss
:root { --hop-page-gutter-right: 48px; }
```

Full width is for the page *frame*, not for every line in it: keep prose and
single inputs in a readable column (`max-width: 720px`, or `60–80ch` for body
copy) and let tables, markdown editors and code panels use the space.

### Card variants

```html
<!-- Normal card: hairline border all around -->
<mat-card>…</mat-card>

<!-- Accent card: 4px colored left edge (active/highlighted item in a stack) -->
<mat-card class="hop-card-accent">…</mat-card>

<!-- Accent with a different edge color -->
<mat-card class="hop-card-accent" style="--hop-card-accent-color: var(--color-warning)">…</mat-card>
```

### Status chips (job/entity lifecycle states)

Never override `mat-chip` colors per-component — use these. On a `mat-chip`
the state class alone is enough; on a plain `span` pair it with the base class
for the pill shape:

```html
<mat-chip class="hop-status-chip-pending">Pending</mat-chip>      <!-- amber -->
<mat-chip class="hop-status-chip-running">Running</mat-chip>      <!-- teal -->
<mat-chip class="hop-status-chip-completed">Completed</mat-chip>  <!-- green -->
<mat-chip class="hop-status-chip-failed">Failed</mat-chip>        <!-- red -->

<span class="hop-status-chip hop-status-chip-running">Running</span>
<span class="hop-status-chip">Neutral / unknown</span>  <!-- base alone = gray -->
```

### Stat / metric cards & icon badges

Dashboard summary metrics — icon in a colored circle, big value, quiet label.
`hop-icon-badge` families: default (navy), `accent`, `success`, `warning`,
`error`, `info`. `hop-stat-card` works on `mat-card` or a plain `div`.

```html
<mat-card class="hop-stat-card">
  <span class="hop-icon-badge success"><mat-icon>check_circle</mat-icon></span>
  <div>
    <span class="hop-stat-value">128</span>
    <span class="hop-stat-label">Completed</span>
  </div>
</mat-card>
```

`hop-icon-badge` also works standalone (list markers, dialog headers).

### Dark code panel

VS Code-style viewer for logs/diffs/test output. Stays dark in **both** themes
(driven by the theme-invariant `--code-panel-*` tokens). Inner `pre`/`code`
are reset automatically:

```html
<div class="hop-code-panel">
  <pre>FAILED tests/test_grouping.py — AssertionError …</pre>
</div>
```

Do not hard-code `#1e1e1e`-style panels per-component — use this class.

### Query block

Labeled monospace query display (JQL, SQL, search DSL) on the light sunken
surface:

```html
<div class="hop-query-block">
  <span class="hop-query-block-label">JQL</span>
  <code>project = REL AND fixVersion = "1.2.0" ORDER BY priority DESC</code>
</div>
```

### Shimmer (running-state rows)

Animated brand-teal sweep over an element's own background — for in-progress
job rows and loading placeholders. Respects `prefers-reduced-motion`. Tint is
adjustable via `--hop-shimmer-tint` (defaults to `--color-accent-bg`):

```html
<div class="job-row hop-shimmer">Publishing release notes…</div>
```

---

## 8. `@heretto/hop-ui` public API (complete)

Everything importable from `@heretto/hop-ui`:

### Components

| Class | Selector | Purpose | Inputs |
|---|---|---|---|
| `HopLoginComponent` | `hop-login` | Login + registration, SSO (Google/Microsoft), org selection. Offers "Create account" only when the backend reports `self_registration` | — |
| `HopForgotPasswordComponent` | `hop-forgot-password` | Request password-reset email | — |
| `HopResetPasswordComponent` | `hop-reset-password` | Token-based password reset | — |
| `HopSSOCallbackComponent` | `hop-sso-callback` | OAuth redirect completion | — |
| `HopAcceptInvitationComponent` | `hop-accept-invitation` | Accept org invitation (`/invite/:token`) | — |
| `HopMainLayoutComponent` | `hop-main-layout` | App shell: white top bar (brand left; profile + settings icon buttons right), sidebar below, router outlet. The sidebar collapses: a toggle at its foot switches between **pinned** open and **collapsed** to a 64px icon rail that springs open over the content on hover (and on keyboard focus; Escape closes it). Each user's choice is remembered in the browser. At ≤768px it is always the rail, opened and closed by the toggle | `appTitle: string`, `logoSrc?: string` (brand image, 36px tall, far left; with `appTitle` set the app name renders beside it after a thin divider — set `appTitle=""` for logo-only; without `logoSrc` the brand falls back to icon + name), `navItems: NavItem[]`, `navMode: 'pinned' \| 'collapsed' = 'pinned'` (how the nav starts for a user who hasn't chosen) |
| `HopAccountComponent` | `hop-account` | Profile editor (email, password, delete) | — |
| `HopAdminComponent` | `hop-admin` | Org admin with a side nav: General (organization name), Users (members + invitations tabs), DTD sets (shown only when the app mounts `/dtd-sets`). The section is the `?section=general\|users\|dtd-sets` query param (default `users`) | — |
| `HopDtdSetsComponent` | `hop-dtd-sets` | DTD sets section of HopAdmin: organization-default select, sets table (status chips, row menu: open, upload new version, make default, download), upload button, packaging guidance. Refreshes while anything is processing | outputs `countChange: number` |
| `HopDtdSetDetailComponent` | `hop-dtd-set-detail` | One DTD set: processing banner, warnings, document types (base vs. specialized), package, agents using it, versions with restore/download, delete. Routed: `admin/dtd-sets/:dtdSetId` | via route params |
| `HopDtdUploadDialogComponent` | `hop-dtd-upload-dialog` | Upload a set or a new version: drop zone + name/version/description, then the six processing steps live | `MatDialog` data: `HopDtdUploadDialogData` (`maxUploadMb`, `setId?`, `setName?`); result: `HopDtdUploadDialogResult` |
| `HopCredentialsComponent` | `hop-credentials` | Credential management: a tab per registered type or group, forms built from each type's field spec, per-row connection testing. Add, edit and delete are shown to organization admins only (the API enforces it); members list and test. The edit form asks for stored secrets again when a URL field changes | — |
| `HopCredentialEditorDialogComponent` | `hop-credential-editor-dialog` | Schema-driven add/edit credential form (opened by HopCredentials) | `MatDialog` data: `HopCredentialEditorDialogData` |
| `HopCredentialTestDialogComponent` | `hop-credential-test-dialog` | Connection-test result: status, timing, request line, response body in a code panel | `MatDialog` data: `HopCredentialTestDialogData` |
| `HopAgentsComponent` | `hop-agents` | Agent list: the whole card opens the agent; an overflow menu holds duplicate, activate, delete | — |
| `HopAgentEditorComponent` | `hop-agent-editor` | Full-page agent editor — AI configuration select, context files, references (URLs and Heretto files with a type and guidance, checked against Heretto when added), memory, and a Test tab. Heretto references are chosen with `hop-heretto-file-field`. A **DTD Set** select on the Validation section (when the app mounts `/dtd-sets`): "Organization default" or a specific usable set, with a summary of the effective set and its warnings. Routed: `new` or `:agentId` | via route params |
| `HopAgentChatComponent` | `hop-agent-chat` | Chat panel for testing an agent; shows the system prompt that produced each reply | `agentId: string \| null`, `agentName: string`, `hasConfiguration: boolean`, `dirty: boolean` |
| `HopInviteDialogComponent` | `hop-invite-dialog` | Invite-member dialog (opened by HopAdmin) | via `MatDialog` |
| `HopHerettoFileFieldComponent` | `hop-heretto-file-field` | Form control for Heretto content (`ControlValueAccessor`). `selection="file"` (default, value `HerettoFile \| null`): empty, paste a file ID, Heretto URL or repository path (checked on Enter/blur; a wrong path lists the folder and offers "Browse this folder") or **Browse…** (filled button when `required`); chosen, a card with title, location, type · connection, **Change** and **Remove**. `selection="files"` (value `HerettoFile[]`): the chosen files as a compact list, each with Remove, and the paste/Browse row below to add more (Browse opens with them chosen). `selection="folder"` (value `HerettoFolder \| null`): a folder card; paste a folder ID, URL or full repository path | `selection: 'file' \| 'files' \| 'folder' = 'file'`, `label`, `hint`, `purpose` (browser subtitle), `dialogTitle?`, `accept: HerettoFileKind[] \| null`, `credentialId: string \| null` (else the org's first; the browser offers all), `required = false`, `placeholder`, `credentialsLink?`; output `fileChange` |
| `HopHerettoBrowserDialogComponent` | `hop-heretto-browser-dialog` | Heretto file browser — connection and repository selects, find by name (filters the folder; **Include subfolders** searches below it, bounded and says when it stopped early), breadcrumbs with up and type-a-path, folder/file list with kinds outside `accept` greyed, a details pane (title, location, modified, ID with copy, Open in Heretto), Select file. Remembers the last folder per connection. Choosing **files**: checkbox rows, choices kept across folders and searches, the details pane lists them (remove, Clear), "Select 3 files". Choosing a **folder**: open it and select it; files greyed, the details pane describes the open folder. Open it with `openHerettoFileBrowser(dialog, data)` → `Observable<HerettoFile \| undefined>`, `openHerettoFilesBrowser` → `HerettoFile[]`, `openHerettoFolderBrowser` → `HerettoFolder` | `MatDialog` data: `HopHerettoBrowserDialogData` |
| `HopDitaContentComponent` | `hop-dita-content` | Rendered DITA topic (DITA-OT HTML5 markup) styled by the theme. Sanitizes with a DITA-aware allowlist (Angular's strips the `id`s xrefs and footnotes need); `#fragment` links scroll in place, other links emit `linkClick` first — call `event.preventDefault()` to route them yourself | `html: string` (from `hop_core.dita.DitaRenderer`) **or** `dita: string` (raw XML, rendered via `POST /dita/render` — needs `include_dita_router=True`), `exclude?: DitaExclusions`, `headingOffset = 0`; outputs `rendered: RenderedDitaTopic`, `linkClick: HopDitaLinkEvent` |
| `HopDataTableComponent` | `hop-data-table` | Standard data table: header-click sorting on every column (opt out per column), optional text filter across columns with a match count and a no-matches row, horizontal scroll on narrow screens. Custom cells via `<ng-template hopCell="key" let-row>` (`HopTableCellDirective` — import it alongside). Put it in a `mat-card` for the standard framed look | `columns: HopTableColumn[]`, `data: T[]`, `filterable = false`, `filterPlaceholder = 'Filter'`, `sortActive: string \| null = null` (initial sort column), `sortDirection: 'asc' \| 'desc' = 'asc'`, `emptyText = 'No data'` |
| `HopConfirmDialogComponent` | `hop-confirm-dialog` | Reusable confirm dialog | `MatDialog` data: `HopConfirmDialogData` |
| `HopInviteSuccessDialogComponent` | — | Post-invite success dialog | `MatDialog` data: `HopInviteSuccessDialogData` |

All components are **standalone** (import directly, no NgModule).

**Data table.** Sorting is on by default: text sorts case-insensitively, and
numbers and `Date`s sort by value, so give date columns a `Date` (or a `value`
accessor returning one) rather than a formatted string. The filter is off
until you set the flag. It matches the lower-cased text of every column that
isn't `filterable: false`:

```html
<mat-card>
  <hop-data-table [columns]="columns" [data]="members" [filterable]="true"
                  filterPlaceholder="Filter members" sortActive="name">
    <ng-template hopCell="role" let-m><mat-chip>{{ m.role }}</mat-chip></ng-template>
    <ng-template hopCell="joined" let-m>{{ m.joined | date: 'mediumDate' }}</ng-template>
  </hop-data-table>
</mat-card>
```

```typescript
columns: HopTableColumn<Member>[] = [
  { key: 'name', label: 'Name' },
  { key: 'email', label: 'Email' },
  { key: 'role', label: 'Role' },
  { key: 'joined', label: 'Joined', filterable: false },
  { key: 'actions', label: '', sortable: false, filterable: false },
];
```

### Types

```typescript
interface NavItem { label: string; icon: string; route: string; adminOnly?: boolean; superuserOnly?: boolean; }
interface HopConfirmDialogData { title: string; message: string; confirmText?: string; cancelText?: string; }
interface Organization { id: string; name: string; slug: string; settings?: any; created_at: string; updated_at?: string; member_count?: number; }
interface OrganizationMember { id: string; user_id: string; user_email: string; role: 'admin' | 'member'; joined_at: string; invited_by?: string; }
interface OrganizationInvitation { id: string; organization_id: string; organization_name: string; email: string; role: 'admin' | 'member'; token: string; invited_by_email: string; expires_at: string; created_at: string; }
interface AccountInfo { id: string; email: string; is_active: boolean; is_superuser: boolean; created_at: string; organization_role?: string; organization_id?: string; organization_name?: string; }
interface AccountUpdate { email?: string; current_password?: string; new_password?: string; }
interface UserOrganizationInfo { id: string; name: string; slug: string; role: string; }
interface LoginResponse { access_token: string; refresh_token: string; token_type: string; expires_at?: number; organizations?: UserOrganizationInfo[]; }
interface SSOProviders { google: boolean; microsoft: boolean; sso_only: boolean; single_org_mode: boolean; self_registration?: boolean; google_client_id?: string; }
type CredentialFieldType = 'text' | 'password' | 'email' | 'url' | 'select' | 'textarea';
interface CredentialFieldOption { value: string; label: string; }
interface CredentialField { name: string; label: string; type: CredentialFieldType; required: boolean; secret: boolean; summary: boolean; placeholder: string; help: string; options: CredentialFieldOption[]; }
interface CredentialTypeSpec { type: string; label: string; group?: string | null; group_label?: string | null; icon: string; description: string; is_ai_configuration: boolean; testable: boolean; fields: CredentialField[]; }
interface CredentialTestExchange { method: string; url: string; status_code: number | null; response_body: string; body_truncated: boolean; duration_ms: number | null; }
interface CredentialTestResult { success: boolean; message: string; details: Record<string, any>; exchange: CredentialTestExchange | null; tested_at: string; }
interface HopCredentialTestDialogData { credentialName: string; typeLabel: string; result: CredentialTestResult | null; }
interface Credential { id: string; type: string; name: string; created_at: string; updated_at?: string; values: Record<string, any>; secrets_set: string[]; }
interface CredentialCreate { type: string; name: string; credentials: Record<string, any>; }
interface CredentialUpdate { name?: string; credentials?: Record<string, any>; }
interface HopCredentialEditorDialogData { credential: Credential | null; types: CredentialTypeSpec[]; groupLabel: string; }
interface HopCredentialEditorResult { type: string; name: string; credentials: Record<string, any>; }
interface AiConfiguration { id: string; name: string; provider: string; provider_label: string; model: string; }
interface ChatMessage { role: 'user' | 'assistant'; content: string; }
interface AgentChatRequest { messages: ChatMessage[]; max_tokens?: number | null; temperature?: number | null; }
interface AgentChatResponse { message: ChatMessage; provider: string; model: string; ai_configuration_name: string; system_prompt: string; }
interface AgentContextFile { id?: string; name: string; content: string; position?: number; }
interface AgentSummary { id: string; name: string; description?: string | null; ai_configuration_id?: string | null; ai_configuration?: AiConfiguration | null; permitted_urls: string[]; context_file_count: number; has_feedback_memory: boolean; is_active: boolean; created_at?: string; updated_at?: string; created_by?: string | null; }
type AgentReferenceType = 'general' | 'style_guide' | 'information_model' | 'terminology';   // the last three are included in every run
interface AgentReference { id?: string | null; kind: 'url' | 'heretto'; guidance: string; url?: string | null; credential_id?: string | null; file_id?: string | null; title?: string | null; path?: string | null; is_map?: boolean; reference_type?: AgentReferenceType | null; credential_name?: string | null; available?: boolean; }
interface HerettoConnection { id: string; name: string; server_url: string; }
interface HerettoResolveResult { file_id: string; title: string; name: string; path?: string | null; is_map: boolean; }
interface Agent extends AgentSummary { context_files: AgentContextFile[]; references: AgentReference[]; feedback_memory: string; }
interface AgentCreate { name: string; description?: string | null; ai_configuration_id?: string | null; context_files?: AgentContextFile[]; references?: AgentReference[]; permitted_urls?: string[] /* older shape */; feedback_memory?: string; is_active?: boolean; }
type AgentUpdate = Partial<AgentCreate>;
type DitaExclusions = Record<string, string[]>;   // { audience: ['expert'] }
interface DitaRenderRequest { content: string; exclude?: DitaExclusions; show_draft?: boolean; heading_offset?: number; }
interface RenderedDitaTopic { html: string; title: string; shortdesc: string | null; topic_id: string | null; topic_type: string; lang: string | null; warnings: string[]; }
interface HopDitaLinkEvent { href: string; external: boolean; event: MouseEvent; }
type HerettoFileKind = 'map' | 'topic' | 'image' | 'other';
interface HerettoFile { id: string; name: string; title: string; kind: HerettoFileKind; is_map: boolean; path?: string | null; folder_id?: string | null; mime_type?: string | null; status?: string | null; last_modified?: string | null /* ISO */; editor_url?: string | null; credential_id: string; credential_name: string; }
type HerettoSelectionMode = 'file' | 'files' | 'folder';
interface HerettoFolder { id: string; name: string; path?: string | null; branch?: string | null; repository?: string | null; credential_id: string; credential_name: string; }
type HerettoFieldValue = HerettoFile | HerettoFile[] | HerettoFolder | null;
interface HopHerettoBrowserDialogData { selection?: HerettoSelectionMode /* set by the open…Browser helpers */; selected?: HerettoFile[] | null /* files: start with these chosen */; title?: string; purpose?: string; accept?: HerettoFileKind[] | null; credentialId?: string | null /* lock to one connection */; fileId?: string | null /* open at it, selected */; folderId?: string | null; selectLabel?: string; credentialsLink?: string | null /* default '/credentials'; null hides */; }
interface HerettoFailure { message: string; reason: 'credentials' | 'not_found' | 'error'; folder_id?: string | null; }
// Also: HerettoEntry, HerettoFolderListing, HerettoFolderRef, HerettoRepository, HerettoSearchMatch, HerettoSearchResult
type HopTableValue = string | number | boolean | Date | null | undefined;
interface HopTableColumn<T = any> { key: string; label: string; sortable?: boolean /* default true */; filterable?: boolean /* default true */; value?: (row: T) => HopTableValue /* default row[key]; drives display (without a hopCell), sorting and filtering */; align?: 'start' | 'end'; }
```

### Services (root-provided, `inject()` them)

```typescript
HopAuthService {
  currentUser$: Observable<...>;
  login(email, password): Observable<LoginResponse>;
  register(email, password, organizationName?): Observable<any>;
  logout(): void;
  refreshToken(): Observable<LoginResponse>;
  isAuthenticated(): boolean;
  forgotPassword(email): Observable<{message}>;
  resetPassword(token, newPassword): Observable<{message}>;
  getSSOProviders(): Observable<SSOProviders>;
  updateTokens(response): void;
  navigateToDashboard(returnUrl?): void;
}

HopOrganizationService {
  currentOrganization$: Observable<Organization>;
  getCurrentOrganization(): Observable<Organization>;
  listUserOrganizations(): Observable<Organization[]>;
  createOrganization({name}): Observable<Organization>;
  updateOrganization({name?, settings?}): Observable<Organization>;
  switchOrganization(orgId): Observable<{access_token, refresh_token, token_type}>;
  listMembers(): Observable<OrganizationMember[]>;
  updateMemberRole(memberId, role): Observable<OrganizationMember>;
  removeMember(memberId): Observable<any>;
  createInvitation({email, role}): Observable<OrganizationInvitation>;
  listInvitations(): Observable<OrganizationInvitation[]>;
}

HopAccountService {
  accountInfo$: Observable<AccountInfo>;
  isAdmin$: Observable<boolean>;
  isSuperuser$: Observable<boolean>;
  getAccountInfo(): Observable<AccountInfo>;
  updateAccount(data: AccountUpdate): Observable<UpdateResponse>;
  deleteAccount(confirm?): Observable<{message}>;
  clearAccountInfo(): void;
  isAdmin(): boolean;
  getCurrentEmail(): string | null;
}

HopAgentService {
  listAgents(): Observable<AgentSummary[]>;             // summaries — no context bodies
  getAgent(agentId): Observable<Agent>;                 // full agent
  createAgent(agent: AgentCreate): Observable<Agent>;
  updateAgent(agentId, changes: AgentUpdate): Observable<Agent>;   // context_files/references replace the list
  deleteAgent(agentId): Observable<{message}>;
  replaceMemory(agentId, feedbackMemory): Observable<Agent>;
  appendFeedback(agentId, feedback, heading?): Observable<Agent>;
  listAiConfigurations(): Observable<AiConfiguration[]>;  // the editor's select options
  listHerettoConnections(): Observable<HerettoConnection[]>;
  resolveHerettoReference(credentialId, identifier): Observable<HerettoResolveResult>;  // file ID, Heretto URL or repository path
  chat(agentId, request: AgentChatRequest): Observable<AgentChatResponse>;  // stores nothing
}
// AgentCreate / AgentSummary carry dtd_set_id: string | null (null = organization default)

// HopHerettoService — browse Heretto through the org's Heretto connections (/heretto, mounted by default)
class HopHerettoService {
  connections(): Observable<HerettoConnection[]>;
  repositories(credentialId): Observable<HerettoRepository[]>;
  openRepository(credentialId, branch, repository): Observable<HerettoFolderListing>;
  openFolder(credentialId, folderId, ancestors = false): Observable<HerettoFolderListing>;
  resolveFolder(credentialId, repo | null, path): Observable<HerettoFolderListing>;   // no repo: folder ID, URL or full path
  search(credentialId, folderId, query): Observable<HerettoSearchResult>;   // by name, folder and below; .truncated
  file(credentialId, fileId): Observable<HerettoFile>;
  resolve(credentialId, identifier): Observable<HerettoFile>;              // file ID, Heretto URL or repository path
}
// Helpers: herettoFailure(httpError) → HerettoFailure, HERETTO_KIND_LABELS,
//          openHerettoFileBrowser / openHerettoFilesBrowser / openHerettoFolderBrowser(dialog, data)

// HopDtdSetService — uploaded DTD sets (needs include_dtd_sets_router=True on the backend)
class HopDtdSetService {
  list(): Observable<DtdSetList>;                         // { default_id, max_upload_mb, sets } — default first; 404 when not mounted
  get(id): Observable<DtdSetDetail>;                       // issues, document_types, package, agents, versions
  setDefault(id): Observable<DtdSetList>;
  upload(file, name, version, description?): Observable<DtdSetVersion>;   // processing continues; poll getVersion
  uploadVersion(id, file, version): Observable<DtdSetVersion>;
  getVersion(id, versionId): Observable<DtdSetVersion>;    // .steps: DtdSetStep[] (done|running|pending|failed)
  restore(id, versionId): Observable<DtdSetDetail>;
  downloadUrl(id, versionId): string;
  delete(id): Observable<{message}>;                       // 409 while default or used by agents
}
// Helpers: BUILTIN_DTD_SET_ID ('oasis-dita-1.3'), dtdSetOptionLabel(set), dtdSetUsable(set)

HopDitaService {
  render(content, options?: Omit<DitaRenderRequest, 'content'>): Observable<RenderedDitaTopic>;  // POST /dita/render
}
// Also exported: sanitizeDitaHtml(html, doc?) → DocumentFragment — the component's sanitizer

HopCredentialService {
  listTypes(): Observable<CredentialTypeSpec[]>;        // what the app registered; drives the form
  listCredentials(): Observable<Credential[]>;          // never includes secrets
  createCredential(credential: CredentialCreate): Observable<Credential>;
  updateCredential(credentialId, changes: CredentialUpdate): Observable<Credential>;  // omit a secret to keep it
  deleteCredential(credentialId): Observable<{message}>;
  testCredential(credentialId): Observable<CredentialTestResult>;  // a failed connection is a 200
}
```

### Guards, interceptor, token, routes

| Export | Kind | Behavior |
|---|---|---|
| `hopAuthGuard` | `CanActivateFn` | Redirects unauthenticated users to `/login` |
| `hopAdminGuard` | `CanActivateFn` | Requires org-admin role |
| `hopSuperuserGuard` | `CanActivateFn` | Requires system superuser |
| `hopAuthInterceptor` | `HttpInterceptorFn` | Attaches Bearer token, auto-refreshes on 401 |
| `HOP_API_URL` | `InjectionToken<string>` | API base URL, defaults `/api/v1` — provide to override |
| `HOP_ROUTES` | `Routes` | Prebuilt: `login`, `forgot-password`, `reset-password`, `auth/sso/complete`, `invite/:token`, `account` (auth-guarded), `admin` and `admin/dtd-sets/:dtdSetId` (auth+admin-guarded) |
| `HOP_AGENT_ROUTES` | `Routes` | Agent pages — `''` (list), `new`, `:agentId`. Mount as `children` of any path; componentless, so they render in the existing outlet |

---

## 9. Canonical app skeleton (copy-paste starting point)

```typescript
// app.config.ts
import { ApplicationConfig } from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideAnimations } from '@angular/platform-browser/animations';
import { hopAuthInterceptor, provideHopUi } from '@heretto/hop-ui';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideRouter(routes),
    provideHttpClient(withInterceptors([hopAuthInterceptor])),
    provideAnimations(),
    provideHopUi(),  // sets form field appearance: 'outline' globally (see §1 Step 4)
  ],
};
```

```typescript
// app.routes.ts
import { Routes } from '@angular/router';
import { hopAuthGuard, hopAdminGuard } from '@heretto/hop-ui';

export const routes: Routes = [
  { path: 'login', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopLoginComponent) },
  { path: 'forgot-password', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopForgotPasswordComponent) },
  { path: 'reset-password', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopResetPasswordComponent) },
  { path: 'auth/sso/complete', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopSSOCallbackComponent) },
  { path: 'invite/:token', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopAcceptInvitationComponent) },
  {
    path: '',
    canActivate: [hopAuthGuard],
    loadComponent: () => import('./shell/shell.component').then(m => m.ShellComponent),
    children: [
      { path: 'dashboard', loadComponent: () => import('./dashboard/dashboard.component').then(m => m.DashboardComponent) },
      { path: 'account', loadComponent: () => import('@heretto/hop-ui').then(m => m.HopAccountComponent) },
      { path: 'admin', canActivate: [hopAdminGuard], loadComponent: () => import('@heretto/hop-ui').then(m => m.HopAdminComponent) },
      { path: 'admin/dtd-sets/:dtdSetId', canActivate: [hopAdminGuard], loadComponent: () => import('@heretto/hop-ui').then(m => m.HopDtdSetDetailComponent) },  // with include_dtd_sets_router
      { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
    ],
  },
  { path: '**', redirectTo: '' },
];
```

```typescript
// shell/shell.component.ts — wraps the hop-ui layout with your nav
import { Component } from '@angular/core';
import { HopMainLayoutComponent, NavItem } from '@heretto/hop-ui';

@Component({
  selector: 'app-shell',
  imports: [HopMainLayoutComponent],
  // logoSrc is optional — omit it to show a hub icon + appTitle text instead.
  template: `<hop-main-layout appTitle="My App" logoSrc="assets/my-logo.png" [navItems]="navItems"></hop-main-layout>`,
})
export class ShellComponent {
  navItems: NavItem[] = [
    { label: 'Dashboard', route: '/dashboard', icon: 'dashboard' },
    // { label: 'Admin only', route: '/x', icon: 'shield', adminOnly: true },
  ];
}
```

The layout automatically appends Account / Administration / System Admin nav
items (role-gated) and renders the top-bar profile + settings menus — do not
re-add them to `navItems`.

Working example of all of the above: `demo/frontend/`. Live component
showcase: the demo's **Widget Library** page
(`demo/frontend/src/app/widgets/widgets.component.ts`).

---

## 10. Rules

**Do**
- Consume tokens: `color: var(--text-secondary)`, `background: var(--surface-sunken)`.
- Use plain Material components — they are already themed.
- Use `<mat-icon>ligature_name</mat-icon>` for icons.
- Use 8px-scale spacing and 8px radii for custom elements; hairline
  (`1px solid var(--border-default)`) for separation.
- Use `.hop-card-accent` for emphasized/selected cards.
- Put page content on `--bg-secondary`; put grouped content in cards.
- Wrap a page in `.hop-page` rather than giving it its own `max-width` +
  `margin: 0 auto`.

**Don't**
- Hard-code hex colors, rgba grays, or `white`/`black` in component styles.
- Add `border`/`box-shadow` to `mat-card` (base border is themed; shorthand
  `border` in a component style will silently kill the accent-edge variant).
- Add top/bottom margins to `mat-form-field` — spacing is global.
- Use raw `#79ECDD` as text on light surfaces (fails WCAG AA — use
  `--color-accent-text`).
- Import the Material Icons font or use filled icons.
- Introduce pills (fully-rounded rectangles) for anything but chips.
- Restyle Material internals per-component; fix it in the token/theme layer.

### Extending tokens (new semantic color)

Add to **both** theme blocks in `ui/src/lib/theme/_tokens.scss`, then consume:

```scss
// :root, [data-theme="light"]
--status-review: #{$color-warning-600};
--status-review-bg: #{rgba($color-warning-500, 0.1)};

// [data-theme="dark"]
--status-review: #{$color-warning-400};
--status-review-bg: #{rgba($color-warning-500, 0.2)};
```

### Dark mode (future)

A complete `[data-theme="dark"]` token block ships **inert** — nothing sets
the attribute. Enabling dark mode later = a ThemeService that toggles
`document.documentElement.dataset.theme` + persists to localStorage. Write
token-consuming styles now and they will theme automatically then.

---

## 11. File map (for maintainers)

| File | Contents |
|---|---|
| `ui/src/lib/theme/_variables.scss` | Raw Sass ramps + scales (brand color ramps live here) |
| `ui/src/lib/theme/_tokens.scss` | Semantic CSS custom properties (light + inert dark) + `--hop-*` aliases |
| `ui/src/lib/theme/_base.scss` | Reset, typography, scrollbars, focus, utility classes |
| `ui/src/lib/theme/_material.scss` | `mat.theme()` M3 setup, `--mat-sys-*` bridge, Material overrides, icon font swap, mobile guardrails |
| `ui/src/lib/theme/_dita.scss` | Rendered-DITA content styles (DITA-OT class names under `.hop-dita`), emitted by the mixin |
| `ui/src/lib/theme/_theme.scss` | `hop-core-theme()` entry mixin + hop utility classes + card variants |
| `ui/src/lib/theme/index.scss` | Public forward (`@use ... as hop`) |
| `ui/src/public-api.ts` | Library export barrel (section 8 mirrors it) |
