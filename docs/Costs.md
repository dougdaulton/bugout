# Costs

Bugout's running costs are declared in
[`backend/pyproject.toml`](../backend/pyproject.toml), under
`[[tool.sane.costs.fixed]]`, and served by Sane's costs plugin
(`sane-plugin-costs`, pinned in `[tool.sane.plugins]`) at
`GET /api/v1/plugins/costs`. Sane watches no bills: the numbers are only what
that file says. Change a cost there; it is read once, at startup.

Reading them takes a Sane service key with `costs.read`, sent as
`Authorization: Bearer ...`. Each service that reads them (Helm, for one) gets
its own app-owned key, so each can be revoked on its own. Sane has no screen
for issuing keys yet; the plugin's README (tortu-community/sane, `plugins/costs`)
shows the short script.

## Not in the declaration yet

- **Placeholder amounts.** Hosting, the bugout.report domain, Resend and
  openrouteservice hold comparable estimates from list prices (Dec 2026), each
  with a note starting "Placeholder" that says what it assumes. Hosting
  assumes a $24/month droplet shared by 8 apps; Resend and openrouteservice
  assume their free plans. Replace them with the invoices.
- **Revenue:** none. The plugin has no place for revenue.
