<!--
SYNC IMPACT REPORT (2026-12-05 — catch up with canon v3.0.0 and the current gates)
=========================================================================
Version change: 3.0.0 (RATIFIED) -> 3.0.1 (PATCH; the owner approved on 2026-12-05)
Rationale: two parts of this document were out of date. The inheritance text still named
canon v2.5.0, though the definition has pinned v3.0.0 since 2026-07-19. Principle VI still
described the old Next.js-only gates (a TypeScript type-check and `db:push` migrations),
though Bugout's logic now lives in a Python backend with Alembic migrations. No principle's
meaning changes: Principle VI now names the gates the Development Workflow section already
lists.

Modified sections:
  - Inheritance & Upstream Canon: canon v2.5.0 -> v3.0.0. Canon principle numbers in this
    document are the former P-numbers, which canon v3.0.0's concordance resolves to its
    §<chapter>.<n> numbers (the former-P aliases are permanent).
  - Principle VI: the gates are the CI gates (backend and screens), migrations go through
    Alembic, additive and idempotent where they touch existing rows.
  - Footer: version 3.0.1; inherits canon v3.0.0.

Dependent files updated in the same change:
  - ✅ charter/bugout-constitution.md — pointer cites derived_from v3.0.0.
  - ✅ charter/bugout-definition.yaml — header comments only (no variable changes).
  - ✅ CLAUDE.md — governance paragraph cites constitution 3.0.1.

--------------------------------------------------------------------------------------

SYNC IMPACT REPORT (2026-12-03 — open sign-up with a proved email)
=========================================================================
Version change: 2.0.0 (RATIFIED) -> 3.0.0 (owner decision; ratified when this PR merges)
Rationale: the owner decided on 2026-12-03 that Bugout's sign-up is open, with email
verification: anyone whose email Google or an emailed sign-in link proves may make an
account and join as a member. MAJOR because Principle IV is redefined: sign-in is no
longer invite-only. Least-privilege visibility of landmarks is unchanged.

Modified sections:
  - Principle IV: "Invite-Only, Least-Privilege Access" -> "Proved-Email Sign-Up,
    Least-Privilege Access". Open sign-up (SIGNUP=open, the default) with a proved email
    only; passwords stay off; SIGNUP=invite keeps the old invite-only gate; a removed
    member needs a new invite; the owner is admin. Visibility rules unchanged.

Dependent files updated in the same change:
  - ✅ charter/bugout-definition.yaml — header and changelog note constitution 3.0.0 (no
    definition variable changes).
  - ✅ CLAUDE.md — governance paragraph cites constitution 3.0.0.
  - ✅ README.md, docs/SANE.md, .env.example, deploy/compose.yml — describe SIGNUP.
  - ✅ .specify/templates and specs/ — nothing cites invite-only; nothing to change.

--------------------------------------------------------------------------------------

SYNC IMPACT REPORT (2026-12-03 — Python backend + Sane App Dev Standard)
=========================================================================
Version change: 1.0.2 (RATIFIED) -> 2.0.0 (RATIFIED, owner-approved amendment)
Rationale: Bugout moved all of its logic into a Python API (FastAPI + SQLAlchemy +
Alembic) with Next.js screens only, and adopted the Sane App Dev Standard, which the
owner ruled (2026-12-02) overrides a repo's own constitution on layout, tooling, CI,
secrets and deploy. The owner approved this amendment as drafted on 2026-12-03 (draft:
_inbox/ho_constitution_amendment_draft_261202.md). MAJOR because two owner rulings are
redefined: DEV-1 retires and DEV-2 reverses. None of the six project principles (I–VI)
changes.

Modified sections:
  - Platform & Stack Constraints: "Current stack" rewritten (Python backend owns logic and
    session; Next.js screens; Postgres 16 everywhere; one-shot migrate service).
    DEV-1 RETIRED.
  - Development Workflow & Quality Gates: "Pre-commit gates" replaced by the CI gates;
    DEV-2 REVERSED (per-repo test suite, run by CI; tortu-mcp repo-tools profile no longer
    required). Delivery posture rewritten (GHCR images by SHA, manual deploy per
    deploy/README.md, health at /api/v1/health).
  - Path references moved to the one-tree root layout (backend/, frontend/, deploy/,
    scripts/; docs/SANE.md, docs/DEMO.md; legacy/pwa/).

Dependent files updated in the same change:
  - ✅ charter/bugout-definition.yaml — stack: next-frontend -> mixed (python-service
    backend + next-frontend, the Sane app profile); version 0.6.
  - ✅ CLAUDE.md — Governance paragraph no longer says "DEV-1 interim".
  - ✅ .specify/templates — no template cites DEV-1, DEV-2 or the tortu-mcp profile;
    nothing to change.

Follow-up TODOs:
  - DONE(dev2-profile): superseded; DEV-2 reversed, no repos.toml profile needed.
  - DONE(sane-migration, stack half): stack re-derived to the Sane app profile and DEV-1
    retired; design_review unchanged.
  - TODO(coverage): measure test coverage against canon VII / 60 targets.
  - TODO(dev3-aaa): close the WCAG AA→AAA gap (unchanged).

--------------------------------------------------------------------------------------

SYNC IMPACT REPORT (2026-07-10 — websites/prime + websites/demo restructure)
==============================================================================
Version change: 1.0.1 (RATIFIED) -> 1.0.2 (RATIFIED, path fix only)
Rationale: Doug reorganized the repo onto the fleet's standard website deployment
structure (prompt: _inbox/prompts/repo-refactor-website.txt): app code moved from
versions/{poc,sane} to websites/prime/versions/{poc,sane}; the demo deploy config
(docker-compose.demo.yml, .env.demo.example, DEMO.md) relocated from
websites/prime/versions/poc/ to its own websites/demo/ (build context points back
at ../prime/versions/poc/ -- same source, DEMO=1 deploy variant, not separate code).
No principle or ruling changed -- this bump only corrects path references in this
document (SANE.md, pwa/, the droplet compose-stack paths) to match the new layout.
Full rationale and file-by-file mapping: _inbox/ho_refactor_websites_260710.md.

--------------------------------------------------------------------------------------

SYNC IMPACT REPORT (2026-07-06 — canon v2.5.0 re-derivation)
==============================================================
Version change: 1.0.0 (RATIFIED) → 1.0.1 (RATIFIED, re-derived)
Rationale: tortu-brain canon bumped v2.4.0 → v2.5.0 (additive batch: P97 three-metric
observability, P98 agent-repo ownership, P99 the Waterfall Gate; P80 replaced — private
comms engine + public GitHub phase; new core-method.md + core-observability.md). Per
Principle 96 (charter drift-guard), the charter must not lag the canon. `charter/
bugout-definition.yaml` bumped to v0.4 (derived_from: v2.5.0, owner_agent: bugout per
P98). This is a PATCH per Bugout's own versioning policy: the delta is additive and
none of Bugout's six project principles change in substance — only the inheritance
references, principle count, and canon pointer update.

Applied:
  - P98 (agent-repo ownership) — Bugout already self-owns; now explicit as
    `owner_agent: bugout` in the definition, ratifying what P98 formalizes.
  - P97 (three-metric observability) — inherited by reference; no project-specific
    observability variable yet declared (none required — informational reporting norm,
    not a gate). Future status-report work should cite `core-observability.md`.
  - P99 (Waterfall Gate) — inherited; formalizes the test→integrate→lock discipline
    already implicit in "Ship Vertically, Gate Every Feature" (Principle VI below).
  - P80 replaced (comms engine + public GitHub phase) — inert for Bugout: DEV-2 already
    points verification at the tortu-mcp repo-tools, never referenced the superseded
    tortu-dev-hub issues bus.
  - No change to any RATIFIED ruling from decisions bugout/1 (DEV-1/2/3, data
    classification, grandfathering) — those stand as-is.

--------------------------------------------------------------------------------------

SYNC IMPACT REPORT (2026-07-05 — original ratification)
==================
Version change: (blank spec-kit template, unratified) → 1.0.0 (DRAFT — pending owner ratification)
Rationale: First Bugout charter. Replaces the unfilled constitution-template.md placeholder
with a real charter deriving from tortu-brain core-constitution v2.4.0 (RATIFIED, 96 principles)
per Principle 95 (spec-kit-per-repo) and 96 (charter drift-guard). `charter/bugout-definition.yaml`
pins the machine facts (derived_from: v2.4.0); this document is the narrative half.

STATUS: RATIFIED 2026-07-05 by the owner (decisions bugout/1). Rulings applied: ratify=yes;
DEV-1 accept-interim; DEV-2 → migrate verification to the tortu-mcp repo-tools (not an in-repo
suite); DEV-3 → WCAG AAA REQUIRED (no longer an accepted deviation); Layer-A
data_classification=sensitive (privacy targets deferred until EU/CA/child users exist);
shipped work grandfathered.

Modified principles (template → charter):
  - [PRINCIPLE_1_NAME] → I. Planning Aid, Not an Official Alert (NON-NEGOTIABLE)
  - [PRINCIPLE_2_NAME] → II. Official-Data Provenance & Fidelity
  - [PRINCIPLE_3_NAME] → III. Mobile-First, Glanceable Safety UX
  - [PRINCIPLE_4_NAME] → IV. Invite-Only, Least-Privilege Access
  - [PRINCIPLE_5_NAME] → V. Fictional-Safe Demo Isolation
  - (added) VI. Ship Vertically, Gate Every Feature

Added sections:
  - Inheritance & Upstream Canon (+ Authority Clause)
  - Platform & Stack Constraints (with recorded deviations)
  - Development Workflow & Quality Gates (with recorded test-posture deviation)
  - Compliance & Release Certification
  - Governance

Recorded deviations from canon (each flagged in decisions set bugout/1 for owner ruling):
  - DEV-1 Stack: self-contained Next.js 15 app using Auth.js v5 (NextAuth) + server actions,
    no separate FastAPI backend / OpenAPI seam. Canon core-stack-frontend forbids NextAuth
    (backend owns session). Interim, pending the planned sane-core migration (see `websites/prime/versions/poc/SANE.md`).
  - DEV-2 Test posture: RULED — migrate verify→push to the **repo-tools built into tortu-mcp**
    (the build server's test-build/test-review), not an in-repo suite. Needs a blessed Bugout
    command profile in ~/.tortu/repos.toml (human-authored). Canon VII / P60 Test-First ≥80%.
  - DEV-3 Accessibility: RULED — WCAG **AAA is required** (owner). Currently at AA (post
    L2-contrast fix); closing the AA→AAA gap is a tracked in-scope follow-up, not a deviation.

Templates requiring updates:
  - ⚠️ .specify/templates/plan-template.md — Constitution Check gate not yet wired to these
    principles (follow-up; deferred pending ratification so we don't wire gates that may change).
  - ✅ charter/bugout-constitution.md — pointer at this canonical charter.
  - ✅ charter/bugout-definition.yaml — machine facts; derived_from v2.4.0.

Follow-up TODOs:
  - DONE(ratify): owner ratified v1.0.0 on 2026-07-05 (decisions bugout/1).
  - DONE(specs-backfill): shipped features grandfathered; new work goes through spec-kit.
  - TODO(dev2-profile): owner blesses a Bugout command profile in ~/.tortu/repos.toml so
    verification runs on the tortu-mcp repo-tools (test-build / test-review).
  - TODO(dev3-aaa): close the WCAG AA→AAA gap (now required, not a deviation).
  - TODO(sane-migration): on migration to sane-core, re-derive stack + design_review to the
    Sane app profile and retire DEV-1.
-->

# Bugout Constitution

## Inheritance & Upstream Canon

This constitution is Bugout's **charter** — a downstream **instance** of the **Tortu Root
Constitution v3.0.0 (RATIFIED)**, `tortu-brain/core/core-constitution.md` (its principles;
local checkout `~/AOF/work/projects/tortu-tools/tortu-brain`) — and its Core companion docs
(`core-stack-frontend.md`, `core-compliance.md`, `core-release-certification.md`,
`core-session-handoff.md`, `core-basis.md`, `core-blacklist.yaml`, `core-memory.md`,
`core-method.md`, `core-observability.md`). **All its principles and the Core docs are
inherited by default.** They are firm defaults, not rigid mandates: where Bugout deviates or
defers, it does so **explicitly and on the record** here or in an ADR — never by silent
omission (canon Governance clause + Principles 36, 45). Charters are instances, never forks.

**Authority Clause.** For all machine-actionable project variables,
`charter/bugout-definition.yaml` — instantiating the root schema `core-definition.yaml` v2.0
and pinning the canon via `derived_from: v3.0.0`, with `owner_agent: bugout` (Principle 98) —
is the authoritative and sacrosanct source (Principle 36). This document is narrative and
defers to it: it states no variable values, and the definition contains no narrative.

**Principle numbers.** Canon v3.0.0 renumbered its principles to the §<chapter>.<n>
scheme. The canon numbers in this document are the former P-numbers; canon v3.0.0's
concordance (`core/core-constitution-concordance.yaml`) resolves each one, and the
former-P aliases are permanent.

The Core Principles below are Bugout's **project-specific** constraints layered on the canon.
Everything else in the canon applies by inheritance without being restated: docs-before-code
(35), no-silent-changes (45), confirm-before-acting (44), complete-artifacts-at-release-gate
(52), UUID-keyed provenance (28), least-privilege (32), secrets-in-env (31), Markdown-canonical
(22), backups/DR (24), and the agentic-development principles (83–99 — worktree isolation,
subagents, context economy, deterministic enforcement, the agent loop, design review, CI,
compounding engineering, build-for-agents, agentic search, autonomy dial, spec-kit-per-repo —
this repo's `.specify/` is the P95 evidence — the charter drift-guard, three-metric
observability (97, `core-observability.md`), agent-repo ownership (98 — Bugout self-owns via
`owner_agent: bugout`), and the Waterfall Gate (99, `core-method.md` — test → integrate → lock
at every tier, which "Ship Vertically, Gate Every Feature" below already practices)).

## Core Principles

### I. Planning Aid, Not an Official Alert (NON-NEGOTIABLE)

Bugout is a personal-preparedness planning aid — it is **never** an authoritative life-safety
alerting system. Every hazard-bearing surface MUST carry the disclaimer and defer to the
official channels (Alert Spokane / CodeRed, Watch Duty, NWS/local emergency management). The
app MUST NOT imply it can substitute for an official evacuation order, and any guidance or
checklist MUST cite its reputable source (FEMA/Ready.gov, Red Cross, CDC, NWS, the county EOC).

**Rationale:** People may make evacuation decisions with this in hand. Over-claiming authority
is the one failure mode that can get someone hurt. Humility and sourcing are safety properties.

### II. Official-Data Provenance & Fidelity

Hazard data comes from **authoritative feeds pulled as data, not scraped pixels**: Spokane
evacuation zones from the official SREC ArcGIS service, fire from NIFC WFIGS, weather hazards
from NWS `api.weather.gov`, quakes from USGS. Coded values MUST be decoded faithfully (e.g.
the SREC `EvacLevel` `01/02/03` → Level 1/2/3 mapping); colors MUST match the official scheme
(L1 green / L2 yellow / L3 red). Bugout MUST NOT fabricate, cache-stale, or silently transform
hazard data, and each layer names its source in the UI. (Canon 28 provenance, 45 no-silent-changes.)

**Rationale:** The whole value proposition is "the same authoritative data, personalized." A
wrong zone or a mis-decoded level is worse than no data.

### III. Mobile-First, Glanceable Safety UX

Bugout is checked on phones, often under stress. The one question — *is my home at risk?* —
MUST be answerable at a glance, and every family-facing capability MUST work mobile-complete
before it is claimed done: the map, the home-risk banner, adding places, the zone switcher.
Interactive targets MUST be comfortably tappable; safety-critical text MUST meet contrast
(the Level-2 legibility fix is the standing example). Admin-heavy authoring MAY be desktop-primary.

**Rationale:** A preparedness tool that only reads well on a desktop has not shipped for the
person standing in their driveway deciding whether to leave.

### IV. Proved-Email Sign-Up, Least-Privilege Access

Landmarks are private by default — a user's home, rally points, and family locations are
sensitive. Sign-up is open (`SIGNUP=open`, the default) but every account MUST rest on a
proved email: Google sign-in only with a verified email, or an emailed one-time link that
proves the inbox. Password sign-up MUST stay off, and an account whose email is unproved
MUST NOT join. A new account joins as a member; `OWNER_EMAIL` is the admin. A member an
admin removed needs a new invite to come back. `SIGNUP=invite` restores invite-only sign-in
(existing user, `OWNER_EMAIL`, `ALLOWED_EMAILS`, or a pending invite managed from the admin
page). Regular users see only their own landmarks plus admin
**shared** landmarks; only an admin can create or remove shared/permanent landmarks. No query
may widen a member's visibility. (Canon 32 least-privilege.)

**Rationale:** This can hold the home addresses of families, possibly including minors. Access
minimalism is a safety property, not a preference. Open sign-up widens who can have an
account, not what any account can see: each member still sees only their own landmarks plus
admin-shared ones, and a proved email keeps strangers from claiming someone else's address.

### V. Fictional-Safe Demo Isolation

The portfolio demo (`DEMO=1`) MUST never weaken production. The insecure demo login and seeder
are hard-gated on the flag and inert without it; all demo data is entirely fictional (no real
names, emails, or PII); the demo runs on an isolated database, volume, and subdomain
(`demo.bugout.report`) and never shares state with production. (Canon 31 secrets-in-env, 32
least-privilege.)

**Rationale:** A public demo earns trust only if it demonstrably cannot leak real data or open
a hole in prod.

### VI. Ship Vertically, Gate Every Feature

Work ships one vertical feature at a time, each verified before it lands: the CI gates MUST be
green (for the backend, ruff, pytest with `alembic check` and the geospatial eval; for the
screens, `tsc --noEmit`, ESLint, the unit and smoke tests and a production `next build`; see
Development Workflow & Quality Gates), user-facing surfaces pass the design-review gate, and the
change carries no placeholders at the release gate (canon 52). Schema changes go through Alembic
migrations, which are additive and idempotent where they touch existing rows.
(Canon 35–38 spec-first delivery, 52 complete-artifacts, 88 design-review, 90 automated
verification.)

## Platform & Stack Constraints

**Current stack:** a Python backend and a Next.js screens app, per the Sane App
Dev Standard. The backend (`backend/`) is FastAPI + SQLAlchemy 2
(async) + Alembic on Python 3.12 (uv), with a pure `domain/` behind ports; it owns
all the logic and the session (hashed server-side sessions, Google OAuth and
emailed sign-in links). The screens (`frontend/`) are Next.js 15 /
React 19 / TypeScript strict / Tailwind 4 / Leaflet, and proxy `/api/*` to the
backend. PostgreSQL 16 in dev, CI and prod; migrations run as a one-shot
`migrate` service. UUID primary keys. The earlier no-login versions live in
`legacy/` for reference only.

**DEV-1 (stack): RETIRED 2026-12-02.** The backend now owns the session and
exposes an OpenAPI seam, as canon `core-stack-frontend.md` (Principle 33)
expects. Auth.js and server actions are gone.

**Accessibility (DEV-3, RULED — owner bugout/1):** **WCAG AAA is required** (the canon gate).
The app is currently at AA (post L2-contrast fix); closing the AA→AAA gap is a tracked, in-scope
follow-up — not a standing deviation.

## Development Workflow & Quality Gates

**Spec-first delivery (canon 35–38):** docs before code — specify → (clarify) → plan → tasks →
implement, one shippable feature at a time. `.specify/` is the in-repo spec-kit evidence
(Principle 95). Work predating this charter (the map app, zones/kits/prepare, the demo instance)
was built ahead of the spec-kit loop; **new** features go through the loop, and whether prior
work gets retroactive `specs/` is an owner scope call (decisions bugout/1).

**Gates (CI, on every pull request):** the guard (every app has its backend
and frontend tests and a secrets template; no committed secret values);
backend ruff, pytest on SQLite and Postgres including `alembic upgrade` +
`alembic check`, and the scored geospatial eval at 100%; screens `next build`,
`tsc --noEmit`, ESLint, unit tests and Playwright smoke tests in demo mode;
both Docker images build. `scripts/test.sh` runs the same locally.
No placeholders at the release gate (canon 52). Design-review gate (canon 88)
unchanged.

**Test posture (DEV-2): REVERSED 2026-12-02.** Bugout keeps a per-repo test
suite, run by CI, per the Sane App Dev Standard. The tortu-mcp repo-tools
profile is no longer required. Canon VII / 60 coverage targets apply; current
coverage is not yet measured, which is a tracked follow-up.

**Delivery posture:** `delivery: manual` until anyone besides the owner uses
the app (Sane App Dev Standard, section 8); then the shared deploy workflow.
Merging to `main` publishes both images to GHCR, tagged with the commit SHA.
The droplet pulls them and runs pull, migrate, up and a health check at
`/api/v1/health`, through `scripts/with-secrets.sh`, as written in
`deploy/README.md`. The demo is the same images with `DEMO=1`
(`deploy/compose.demo.yml`). The droplet runs Traefik until it moves
to the shared Caddy (`compose.traefik.yml` bridges it). Never deploy dirty
code; never rewrite `main` history.

## Compliance & Release Certification

Per canon Principles 81–82 and `core-compliance.md` / `core-release-certification.md`, the
compliance vetting gate is mandatory and its outcome recorded here (preliminary; items marked
⚠️ need owner confirmation via decisions bugout/1):

- **Layer A — Product / Organizational (RULED — owner bugout/1).** Bugout holds users' **home
  and family locations** and emails and may include minors. `data_classification` is ruled
  **`sensitive`**; **GDPR/CCPA (+COPPA-style) targets are deferred** (`product_org: [none]`)
  until EU/CA/child users exist, then wired. No PHI; **PCI out of scope by design** (no payments).
- **Layer B — Repo / Release.** Definition declares `repo_release: [OpenSSF, CodeQL,
  secrets-scanning]` as **declared targets, not yet wired** — CI wiring is the follow-up; the
  declaration is the gate.
- **Layer C — Infrastructure & Supply Chain.** Self-hosted (droplet). On the planned sane-core
  migration Bugout inherits the Sane base baseline and proves only its delta; `infra_supply:
  [none]` until then.

## Governance

This constitution supersedes ad-hoc decisions in individual `specs/`, `plan.md`, or `tasks.md`
files. When a plan conflicts with a principle here, the principle wins; the plan is revised or
the constitution is amended first.

**Inheritance & deterministic read (canon Governance clause):** This charter is an instance of
`core-constitution.md`, not a fork. Any ratification or amendment MUST first **deterministically
read** the upstream canon (`tortu-brain/core/core-constitution.md` at the version pinned by
`derived_from` in `charter/bugout-definition.yaml`, plus the core-* docs) and all
`~/.claude/rules/*.md`, and cite them. A deviation is valid only when stated explicitly here or
in an ADR. Amendments that change a machine-actionable value update `bugout-definition.yaml`,
validated fail-closed against `core-definition.yaml`. This charter MUST NOT lag the canon (P96):
when the root bumps, the charter is re-derived deliberately and on the record.

**Amendment procedure:**
1. Open a PR updating `.specify/memory/constitution.md` with a refreshed Sync Impact Report.
2. Identify every dependent template/spec/doc and update them in the same PR or open TODOs.
3. Approval requires the project owner; major (breaking) amendments require explicit owner
   confirmation.

**Versioning policy (this document):** MAJOR = remove/redefine/invert a principle or remove a
section; MINOR = add a principle/section or materially expand one; PATCH = clarifications and
non-semantic refinements.

**Compliance review:** every PR states which principles it touches and that it remains
compliant; `/speckit.plan` runs the Constitution Check gate; `/speckit.analyze` flags drift.

**Runtime development guidance:** see `CLAUDE.md` (repo root) and `~/.claude/CLAUDE.md` +
`~/.claude/rules/*.md` for the global house rules this charter extends rather than replaces.

**Version**: 3.0.1 (RATIFIED on merge) | **Ratified**: 2026-07-05 (owner, decisions bugout/1)
| **Last Amended**: 2026-12-05 (canon v3.0.0 text and Principle VI's gates brought up to date)
| **Inherits**: tortu-brain core-constitution v3.0.0 (RATIFIED), pinned via
`charter/bugout-definition.yaml` `derived_from`
