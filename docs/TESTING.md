# Testing: is it right?

Every pull request runs [CI](../.github/workflows/ci.yml):

- **Backend:** ruff (lint and format), pytest on Postgres, and the deploy
  step (`python -m app.cli db upgrade`) + `alembic check` on an empty
  Postgres, so a model change without a migration fails.
- **Screens:** type-check, ESLint, a production build, and browser smoke tests
  (Playwright) against demo mode: browsing the map signed out, sign-in, the
  Level 2 banner, the outage-reads-as-unknown banner, adding and deleting a
  place, and the sign-in link page.
- **Images:** both Docker images build.
- **Sane's shared gates** (copies of tortu-ai/sane's reusable workflows,
  `.github/workflows/sane-*.yml`):
  - **Security:** gitleaks over the pull request's commits (`.gitleaks.toml`),
    Semgrep with the community rules plus Sane's XSS rules (`.semgrep/`),
    `pip-audit` and `pnpm audit` (high or critical). Also weekly, when
    gitleaks scans the whole history.
  - **Licences:** no GPL or AGPL dependency, Python or Node.
  - **Tenant isolation:** the tests marked `isolation` (`pytest -m isolation`):
    one group's landmarks never reach another group.
  - **Accessibility:** axe-core at WCAG 2.1 AA on the login, map (signed out
    and in), preparedness and admin screens, light and dark, in demo mode (`pnpm test:a11y`).
- **Publishing** (`publish.yml`, on main): Security again plus a Trivy scan of
  both images, failing on HIGH or CRITICAL vulnerabilities that have a fix,
  before the images are pushed.

## Geospatial eval

The grading core is scored against a labeled set of fictional cases in
[`backend/eval/cases.json`](../backend/eval/cases.json): edges,
corners, overlapping zones, zones with holes, two-part zones, "All Clear" and
pre-plan codes, free-text level labels, and routes that cross, skirt or avoid
hazards. `uv run python eval/run.py` (from `backend/`) prints the table, and `--docs` also writes it below; CI fails below 100%.

<!-- eval:start -->
| Check | Cases | Passed |
|---|---:|---:|
| Zone for a place | 16 | 16 |
| Reading a zone's level | 18 | 18 |
| Is the way out safe? | 7 | 7 |
| **All** | **41** | **41** |
<!-- eval:end -->
