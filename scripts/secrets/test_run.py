"""Tests for the secrets switch. Run: python3 -m unittest discover -s scripts/secrets"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


run = _load("secrets_run", HERE / "run.py")
onepassword = _load("secrets_onepassword", HERE / "providers" / "onepassword.py")

TEMPLATE = """\
SECRETS_PROVIDER=env
SECRETS_APP=demoapp
APP_ENV=dev
OP_VAULT=
# a comment line
API_KEY=
DB_PASSWORD=
EXTRA_KEY=     # optional
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".env.example").write_text(TEMPLATE)

    def tearDown(self):
        self.tmp.cleanup()

    def write_env(self, text: str):
        (self.root / ".env").write_text(text)


class ParseTests(Base):
    def test_hints_and_values(self):
        entries = {e.key: e for e in run.parse(self.root / ".env.example")}
        self.assertEqual(entries["SECRETS_APP"].value, "demoapp")
        self.assertEqual(entries["DB_PASSWORD"].value, "")
        self.assertTrue(entries["EXTRA_KEY"].optional)
        self.assertFalse(entries["API_KEY"].optional)

    def test_quoted_value_keeps_hash(self):
        self.write_env('API_KEY="abc #123"  # a note\n')
        self.assertEqual(run.parse(self.root / ".env")[0].value, "abc #123")


class EnvProviderTests(Base):
    def test_values_come_from_dot_env(self):
        self.write_env("API_KEY=from-file\nDB_PASSWORD=pw\n")
        env, cmd = run.build(self.root, ["app"], {"PATH": "/bin"})
        self.assertEqual(cmd, ["app"])
        self.assertEqual(env["API_KEY"], "from-file")
        self.assertEqual(env["DB_PASSWORD"], "pw")
        self.assertEqual(env["APP_ENV"], "dev")
        self.assertNotIn("EXTRA_KEY", env)

    def test_environment_beats_dot_env(self):
        self.write_env("API_KEY=from-file\n")
        env, _ = run.build(self.root, ["app"], {"API_KEY": "from-env"})
        self.assertEqual(env["API_KEY"], "from-env")

    def test_no_dot_env_still_runs(self):
        env, cmd = run.build(self.root, ["app"], {})
        self.assertEqual(cmd, ["app"])
        self.assertNotIn("API_KEY", env)

    def test_unknown_provider_is_refused(self):
        self.write_env("SECRETS_PROVIDER=keepass\n")
        with self.assertRaises(SystemExit) as ctx:
            run.build(self.root, ["app"], {})
        self.assertIn("1password", str(ctx.exception))


def fake_item(*fields, item_id="itm1", title="demoapp-prod"):
    """An item as `op item get --format json` prints it (values included)."""
    out = []
    for i, (label, section) in enumerate(fields):
        f = {"id": f"fld{i}", "label": label, "type": "CONCEALED", "value": f"secret-{i}"}
        if section is not None:
            f["section"] = {"id": section, "label": section.title()}
        out.append(f)
    return {"id": item_id, "title": title, "fields": out}


class OnePasswordProviderTests(Base):
    def keys(self):
        return [e for e in run.parse(self.root / ".env.example") if e.key not in run.SETTINGS]

    def settings(self, **over):
        return {"SECRETS_APP": "demoapp", "APP_ENV": "prod", "OP_VAULT": "vaultid123", **over}

    def prepare(self, item, **over):
        asked = []

        def get_item(vault, name):
            asked.append((vault, name))
            return item

        env, cmd = onepassword.prepare(
            self.keys(), self.settings(**over), ["app", "--flag"],
            get_item=get_item, which=lambda name: "/usr/bin/op",
        )
        return env, cmd, asked

    def test_one_item_per_app_and_env_fields_by_label(self):
        item = fake_item(("API_KEY", "keys"), ("DB_PASSWORD", None), ("EXTRA_KEY", "add more"))
        env, cmd, asked = self.prepare(item)
        self.assertEqual(asked, [("vaultid123", "demoapp-prod")])
        self.assertEqual(cmd, ["op", "run", "--", "app", "--flag"])
        self.assertEqual(env["API_KEY"], "op://vaultid123/itm1/keys/fld0")
        self.assertEqual(env["DB_PASSWORD"], "op://vaultid123/itm1/fld1")
        self.assertEqual(env["EXTRA_KEY"], "op://vaultid123/itm1/fld2")

    def test_no_value_leaves_the_provider(self):
        item = fake_item(("API_KEY", "keys"), ("DB_PASSWORD", None))
        env, _, _ = self.prepare(item)
        self.assertFalse(any("secret-" in v for v in env.values()))

    def test_optional_key_skipped_when_field_is_missing(self):
        env, _, _ = self.prepare(fake_item(("API_KEY", None), ("DB_PASSWORD", None)))
        self.assertNotIn("EXTRA_KEY", env)
        self.assertIn("API_KEY", env)

    def test_missing_required_field_is_named(self):
        with self.assertRaises(SystemExit) as ctx:
            self.prepare(fake_item(("API_KEY", None)))
        self.assertIn("DB_PASSWORD", str(ctx.exception))
        self.assertIn("demoapp-prod", str(ctx.exception))

    def test_duplicate_label_is_refused(self):
        with self.assertRaises(SystemExit) as ctx:
            self.prepare(fake_item(("API_KEY", "a"), ("API_KEY", "b"), ("DB_PASSWORD", None)))
        self.assertIn("API_KEY", str(ctx.exception))

    def test_app_env_picks_the_item(self):
        _, _, asked = self.prepare(
            fake_item(("API_KEY", None), ("DB_PASSWORD", None)), APP_ENV="demo"
        )
        self.assertEqual(asked, [("vaultid123", "demoapp-demo")])

    def test_needs_vault_and_cli(self):
        with self.assertRaises(SystemExit):
            onepassword.prepare(self.keys(), self.settings(OP_VAULT=""), ["app"])
        with self.assertRaises(SystemExit):
            onepassword.prepare(self.keys(), self.settings(), ["app"], which=lambda n: None)

    def test_values_in_dot_env_are_not_fetched(self):
        self.write_env("SECRETS_PROVIDER=1password\nOP_VAULT=v1\nAPI_KEY=local\n")
        provider = run.load_provider("1password")
        real = provider.prepare

        def offline(keys, settings, command):
            return real(
                keys, settings, command,
                get_item=lambda v, n: fake_item(("DB_PASSWORD", None), title=n),
                which=lambda n: "op",
            )

        with mock.patch.object(provider, "prepare", offline), mock.patch.object(
            run, "load_provider", lambda name: provider
        ):
            env, cmd = run.build(self.root, ["app"], {})
        self.assertEqual(env["API_KEY"], "local")
        self.assertEqual(env["DB_PASSWORD"], "op://v1/itm1/fld0")
        self.assertEqual(cmd[:3], ["op", "run", "--"])

    def test_nothing_to_fetch_runs_the_command_as_is(self):
        env, cmd = onepassword.prepare([], self.settings(), ["app"], get_item=None,
                                       which=lambda n: "op")
        self.assertEqual((env, cmd), ({}, ["app"]))


if __name__ == "__main__":
    unittest.main()
