# History

This repository starts with one large import commit. This page explains
where the code came from and why its earlier history is not here.

## Where the code came from

Bugout was built from June to December 2026 in the private repository
`dougdaulton/bugout-alpha`. It began as FireTracker, a near-term wildfire
and evacuation map for the Spokane area, and was renamed Bugout in June.

The import commit copies the tree of `bugout-alpha` at commit `3052ac8`
(2 December 2026), file for file, with two folders left out:

- `_inbox/`, the working notes and handoffs between agents and servers;
- `legacy/`, the earlier no-login versions (a Google Apps Script page and a
  small PWA), which the current app replaced.

Some milestones from that history:

| When | What |
|------|------|
| June 2026 | FireTracker: fire perimeters, the official SREC evacuation layer, sign-in and landmarks |
| June 2026 | Renamed Bugout; hazard catalog, bug-out kits, live NWS alerts |
| July 2026 | Admin members page, the demo instance, GitHub Spec Kit and the charter |
| December 2026 | All logic moved into a Python API; the Sane App Dev Standard layout, CI and secrets switch |

## Why the history was left behind

The old history and the two folders above hold things that should not go
public: personal email addresses, server notes, and a home location. A
fresh start was chosen, so that nothing private can surface from an old
commit later.

The full history is kept, unchanged, in the private
`dougdaulton/bugout-alpha` repository.

## What changed after the import

Changes after the import commit are ordinary commits and pull requests,
reviewed like any other change. See the git log.
