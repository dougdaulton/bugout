# Security

## Report a flaw privately

Please don't open a public issue for a security flaw. Use GitHub's private vulnerability reporting instead:

1. Open the [Security tab](https://github.com/dougdaulton/bugout/security) of this repository.
2. Press **Report a vulnerability**.
3. Say what you found, how to reproduce it, and what it could let someone do.

Only the maintainer sees the report. You'll get an answer as soon as it's been read; Bugout is maintained by one person, so allow a few days.

## What's in scope

- The code in this repository: the API (`backend/`), the screens (`frontend/`) and the deploy files (`deploy/`).
- The live site, [bugout.report](https://bugout.report), and the demo, [demo.bugout.report](https://demo.bugout.report).

Sign-in, sessions and accounts come from [Sane](https://github.com/tortu-ai/sane). A flaw there is best reported on Sane's own Security tab.

Please don't test against other people's accounts or data, and don't run load tests against the live site. The demo holds only fictional data and resets every 6 hours.

## Supported versions

Bugout has no tagged release yet. Fixes land on `main` and deploy from there.

## How the code is checked

Every pull request runs secret scanning, Semgrep, dependency audits and a tenant-isolation test; images are scanned with Trivy before they're published. Details are in [docs/TESTING.md](docs/TESTING.md).
