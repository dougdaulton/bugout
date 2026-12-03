# Built with AI

I build Bugout with AI coding agents, and I want to be plain about how.

## What the history shows

- Three commits on `main` carry a `Co-Authored-By: Claude` trailer: the first
  deploy setup (Dockerfile, entrypoint, compose file) and two deploy notes. The
  rest of `main` doesn't record which tools wrote it.
- The repo runs on GitHub Spec Kit (`.specify/`), set up for Claude Code, with a
  charter in `charter/` that sets the rules every change follows.
- Every commit on the branch that moved Bugout to a Python backend (December
  2026) carries a `Co-Authored-By: Claude` trailer.

## How that branch was made

Claude Code wrote it at my direction. I made the calls; it did the work and
reported back:

1. I asked for all of the logic to move into Python, with the screens left to
   the frontend library, and for it to be ready to move onto Sane later.
2. I said yes to building and checking the screens.
3. I asked for a review of what else should improve, got a ranked list of ten,
   and said "fix all of them".
4. I picked the license (Apache-2.0).
5. I ruled on where the Sane App Dev Standard and this repo disagreed, and
   designed the secrets switch: one committed template, a git-ignored `.env`,
   and a setting that picks the file or a password manager.

## How I check it

I don't take an agent's word that something works. Every pull request runs the
checks in the [README](../README.md#is-it-right-how-its-checked): unit and API
tests on SQLite and Postgres, a migration check, a scored geospatial eval with
labeled cases, browser smoke tests and Docker builds. The eval earned its place
on day one: it caught free-text zone labels like "Ongoing" being read as
Level 3, which was fixed before merge.

What CI can't check (Google sign-in, the live fire and evacuation feeds, a real
deploy) stays my job, and the pull request says which of those were tested.
