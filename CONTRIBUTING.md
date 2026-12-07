# Contributing

Bugout is a small personal project, maintained by one person. Issues are welcome: bugs, wrong zone or fire data, unclear wording, or a translation fix. For anything bigger than a small fix, open an issue first so we can agree on it before you write code.

Security flaws go through [SECURITY.md](SECURITY.md), not a public issue.

## Run it and test it

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for setup. Before you open a pull request, run what CI runs:

```bash
scripts/test.sh --postgres --e2e
```

Use demo or fictional data only, in code, tests and screenshots: never a real person's name, email or address.

## Commits and pull requests

- One change per pull request. Pull requests are squash-merged, so each lands as one commit on `main`.
- The title is the squash title, prefixed with this repo's next number: `YY.RN.CN Short description` (for example `26.00.097 Fix the route check's legend`). CN is three digits.
- The description is the squash body: `* ` bullets, one short point each.
- New features go through GitHub Spec Kit (`.specify/`) and must keep to the [charter](charter/bugout-constitution.md).
- Only the maintainer merges.

## Licence

By contributing, you agree that your work is licensed under [Apache-2.0](LICENSE), like the rest of the project.
