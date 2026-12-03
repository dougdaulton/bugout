"""Bugout's own strings: the .po files, and errors and notices in the request's language."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from babel.messages.pofile import read_po
from sane_core.demo import seed_demo
from sane_core.i18n import add_catalog, is_machine_translated, translate

from app.adapters.sane.maps import MapsHazardFeed, bugout_layers, register_layers
from app.api import create_app
from app.api.app import LOCALES
from app.domain.demo import DEMO_SCENARIO_NOTICE, DEMO_SCENARIO_NOTICE_KEY

from . import test_api
from .fakes import FakeAlerts, FakeGeocoder, FakeRouter
from .test_api import client, demo_login, make_settings

# test_api's fixture that points Sane's settings at the test database.
configure = test_api.configure

pytestmark = pytest.mark.anyio

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _strings(language: str) -> dict[str, str]:
    path = LOCALES / language / "LC_MESSAGES" / "bugout.po"
    with Path(path).open("rb") as handle:
        return {str(m.id): str(m.string) for m in read_po(handle) if m.id}


def test_every_language_has_englishs_keys_and_placeholders():
    english = _strings("en")
    assert english and all(key.startswith("bugout.") for key in english)
    for language in ("es", "fr"):
        own = _strings(language)
        assert sorted(own) == sorted(english), language
        for key, text in english.items():
            assert own[key], (language, key)
            assert set(PLACEHOLDER.findall(own[key])) == set(PLACEHOLDER.findall(text)), key


def test_spanish_and_french_are_marked_as_machine_translated():
    add_catalog(LOCALES, domain="bugout")
    assert not is_machine_translated("en", domain="bugout")
    assert is_machine_translated("es", domain="bugout")
    assert is_machine_translated("fr", domain="bugout")


def test_the_demo_notice_has_a_string():
    add_catalog(LOCALES, domain="bugout")
    assert translate(DEMO_SCENARIO_NOTICE_KEY, "en") == DEMO_SCENARIO_NOTICE
    assert translate(DEMO_SCENARIO_NOTICE_KEY, "es") != DEMO_SCENARIO_NOTICE


@pytest.fixture
async def scenario_app(configure, database_url):
    """The demo, with its made-up fire served through the maps plugin."""
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    register_layers(bugout_layers(scenario=True))
    app = create_app(
        make_settings(database_url, demo=True),
        hazards=MapsHazardFeed(notice=DEMO_SCENARIO_NOTICE, notice_key=DEMO_SCENARIO_NOTICE_KEY),
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        router=FakeRouter(),
    )
    async for s in app.state.container.db.session():
        await seed_demo(s)
    yield app
    await app.state.container.close()


async def test_errors_and_the_demo_notice_follow_accept_language(scenario_app):
    async with client(scenario_app) as c:
        await demo_login(c)
        r = await c.delete("/api/v1/landmarks/nope", headers={"Accept-Language": "es-MX"})
        assert r.status_code == 404 and r.json()["error"] == "not_found"
        assert r.json()["message"] == "No se encontró el punto"
        assert r.headers["content-language"] == "es-MX"

        r = await c.post("/api/v1/landmarks", json={"name": "x"}, headers={"Accept-Language": "fr"})
        assert r.status_code == 422
        assert r.json()["message"] == "Repère non valide : « kind » est obligatoire"

        r = await c.delete("/api/v1/landmarks/nope")
        assert r.json()["message"] == "Landmark not found"

        es = (await c.get("/api/v1/map-data", headers={"Accept-Language": "es"})).json()
        en = (await c.get("/api/v1/map-data")).json()
        assert en["notice"] == DEMO_SCENARIO_NOTICE
        assert es["notice"] and es["notice"] != en["notice"]
