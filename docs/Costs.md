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
for issuing keys yet; the plugin's README (tortu-ai/sane, `plugins/costs`)
shows the short script.

## Not in the declaration yet

- **Blank amounts.** Hosting (Bugout's share of the DigitalOcean droplet), the
  bugout.report domain, Resend and openrouteservice have no figure yet. The
  plugin needs an amount, so each is declared at 0 with a note starting
  "Amount not filled in yet". Until they are filled in from the invoices, the
  monthly total understates what Bugout costs.
- **Revenue:** none. The plugin has no place for revenue.
