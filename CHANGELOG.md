# Changelog

Notable changes, newest first. Every merge to `main` is one numbered commit (`YY.RN.CN`); everything before the first public release is RN `00`. Earlier history, from June 2026, is in [docs/HISTORY.md](docs/HISTORY.md).

## Unreleased (26.00)

### December 2026

- **Docs:** README rebuilt to the project standard; new features, screenshots, development and testing pages; security and contributing guides. (26.00.096)
- **CI:** a check strips the Claude Code footer from pull request descriptions. (26.00.095)
- **Credits:** OpenStreetMap and openrouteservice credited on the map, Nominatim's limits respected, and a prior-art page. (26.00.094)
- **Deploy:** sane-core installs without a deploy key now that Sane is public. (26.00.093)
- **Deploy:** `www.bugout.report` redirects to `bugout.report`. (26.00.092)
- **Demo:** "Replay Aug 2026" replays the real Old Trails Fire from NIFC's perimeters. (26.00.091)
- **Secrets:** each environment reads its keys from one 1Password item. (26.00.090)
- **Demo:** "Simulate a fire" places a made-up fire around your home, shaped by wind and terrain, with level rings. (26.00.083 to 26.00.088)
- **Docs:** the repository readied for going public. (26.00.082, 26.00.084)
- **Sane:** runs on sane-core 1.1.0a3. (26.00.079)
- **Routes:** openrouteservice called at its new host, `api.heigit.org`. (26.00.077)
- **Sign-up:** open to anyone with a proved email; `SIGNUP=invite` keeps it closed. (26.00.075)
- **Map:** a hung status check shows "status unknown", never "no order". (26.00.070)
- **Map:** visitors browse fire, zones and alerts without an account. (26.00.066)
- **Import:** one-time import of a pre-Sane Bugout database. (26.00.062)
- **Demo:** runs on Sane's demo mode and reset job. (26.00.060)
- **CI:** Sane's security, licence, tenant-isolation and accessibility gates; Trivy scan before publishing. (26.00.054, 26.00.061)
- **Languages:** all words moved into string files; Spanish and French added. (26.00.051)
- **Costs:** running costs declared for Sane's costs plugin. (26.00.048)
- **Keys and mail on Sane:** the openrouteservice key is an encrypted Sane Connection, managed at `/admin`. (26.00.040)
- **Maps on Sane:** fire and evacuation layers come from Sane's maps plugin. (26.00.034)
- **Sign-in on Sane:** members are Sane users; Google and emailed-link sign-in. (26.00.021)
- **Sane:** API runs on sane-core, tables in the `bugout` schema. (26.00.007, 26.00.011)
- **Start:** imported from the private `bugout-alpha` repository. (26.00.004)
