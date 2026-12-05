"""Provider `1password`: each key comes from 1Password through the op CLI.

Every key becomes a secret reference in the environment, and the command runs
under `op run`, which swaps each reference for its value in memory. No value is
written to disk.

One item per app and environment, named <app>-<env> (bugout-prod, bugout-demo,
bugout-dev). Inside it, each key is a field whose label is the key's name
(SECRET_KEY, POSTGRES_PASSWORD, ...). Sections are only headings: a field can
sit in any section, or in none. A key marked `# optional` in the template is
skipped when the item has no field with its name; a required key that's missing
stops the command before it starts, naming the missing labels.

To find the fields, the item is read once as JSON (`op item get`). That output
carries the values too: they stay in this process's memory, are never printed,
and are dropped as soon as the labels are known. The references handed to
`op run` use IDs (vault, item, section, field), so a label or a section heading
may hold any character.

Needs: the op CLI signed in (laptop) or OP_SERVICE_ACCOUNT_TOKEN set (droplet),
and OP_VAULT set to the vault's ID (a reference can't hold the colon in the
vault's name, "Agents: tortu.ai").
"""

from __future__ import annotations

import json
import shutil
import subprocess

# Sections that 1Password reports for a field outside any named section.
_NO_SECTION = {"", "add more"}


def item_name(settings) -> str:
    return f"{settings['SECRETS_APP']}-{settings['APP_ENV']}"


def read_item(vault: str, item: str) -> dict:
    """Return the item as op prints it in JSON. Holds values: never print it."""
    done = subprocess.run(
        ["op", "item", "get", item, "--vault", vault, "--format", "json"],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise SystemExit(
            f"secrets: can't read 1Password item {item!r} in vault {vault}"
            " (does it exist, and can this account read it?)"
        )
    return json.loads(done.stdout or "{}")


def references(vault: str, item: dict) -> dict[str, str]:
    """Map each field label to an op:// reference built from IDs. Keeps no values."""
    refs: dict[str, str] = {}
    twice: set[str] = set()
    for f in item.get("fields") or []:
        label = (f.get("label") or "").strip()
        if not label or not f.get("id"):
            continue
        section = (f.get("section") or {}).get("id") or ""
        parts = [vault, item["id"]]
        if section not in _NO_SECTION:
            parts.append(section)
        parts.append(f["id"])
        if label in refs:
            twice.add(label)
        refs[label] = "op://" + "/".join(parts)
    if twice:
        raise SystemExit(
            f"secrets: more than one field is labelled {', '.join(sorted(twice))}"
            f" in 1Password item {item.get('title', '')!r}; keep one of each"
        )
    return refs


def prepare(keys, settings, command, *, get_item=read_item, which=shutil.which):
    for need in ("SECRETS_APP", "APP_ENV", "OP_VAULT"):
        if not settings.get(need):
            raise SystemExit(f"secrets: SECRETS_PROVIDER=1password needs {need} in .env")
    if not which("op"):
        raise SystemExit("secrets: SECRETS_PROVIDER=1password needs the op CLI on PATH")
    if not keys:
        return {}, command

    name = item_name(settings)
    item = get_item(settings["OP_VAULT"], name)
    if not item.get("id"):
        raise SystemExit(f"secrets: 1Password gave no ID for item {name!r}")
    refs = references(settings["OP_VAULT"], item)
    del item  # it holds the values; only the references are kept
    missing = [e.key for e in keys if not e.optional and e.key not in refs]
    if missing:
        raise SystemExit(
            f"secrets: 1Password item {name!r} has no field labelled {', '.join(missing)}"
        )
    env = {e.key: refs[e.key] for e in keys if e.key in refs}
    return env, ["op", "run", "--", *command]
