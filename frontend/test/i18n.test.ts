import { afterEach, describe, expect, it, vi } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";
import {
  LANGUAGES,
  MACHINE_TRANSLATED_LANGUAGES,
  languageOf,
  negotiateLocale,
  resolveLocale,
  supportedLocale,
} from "@/i18n/config";
import { META_KEY, buildMessages, isMachineTranslated, mergeMessages, type Messages } from "@/i18n/messages";
import { api } from "@/lib/api/client";
import { LEVEL_GUIDE, STATUS_INFO } from "@/lib/firetracker/sources";
import { ALERT_SEVERITY } from "@/lib/hazards/alerts";
import { HAZARD_SOURCES, HAZARDS, HAZARDS_WITH_GUIDANCE, ACTION_BY_HAZARD } from "@/lib/hazards/hazards";
import {
  BASE_KIT,
  HAZARD_KITS,
  KIT_SOURCES,
  SERVICES_AT_RISK,
  SHELTER_KIT,
  SHELTER_SOURCES,
} from "@/lib/hazards/kits";
import { readLocaleCookie, syncLocaleCookie } from "@/lib/i18n/locale-cookie";

const FILES = { en, es, fr } as unknown as Record<(typeof LANGUAGES)[number], Messages>;

afterEach(() => {
  vi.unstubAllGlobals();
});

function leaves(tree: Messages, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, value] of Object.entries(tree)) {
    if (key === META_KEY) continue;
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out.set(path, value);
    else for (const [k, v] of leaves(value, path)) out.set(k, v);
  }
  return out;
}

/** The ICU arguments a message uses: `{name}`, `{n, plural, ...}`, `{n, number}`. */
function argumentsOf(text: string): string[] {
  return [...new Set([...text.matchAll(/\{\s*([A-Za-z_]\w*)\s*[,}]/g)].map((m) => m[1]))].sort();
}

/** The rich-text tags a message uses: `<b>`, `<link>`. */
function tagsOf(text: string): string[] {
  return [...new Set([...text.matchAll(/<([a-z]+)>/g)].map((m) => m[1]))].sort();
}

describe("locale choice", () => {
  it("canonicalises supported tags and refuses others", () => {
    expect(supportedLocale("es_mx")).toBe("es-MX");
    expect(supportedLocale(" FR ")).toBe("fr");
    expect(supportedLocale("de")).toBeNull();
    expect(supportedLocale(null)).toBeNull();
  });

  it("names the language whose strings a locale uses", () => {
    expect(languageOf("fr-CA")).toBe("fr");
    expect(languageOf("de")).toBe("en");
  });

  it("prefers the user's cookie, then the browser, then English", () => {
    expect(negotiateLocale("de-DE, es-MX;q=0.9")).toBe("es-MX");
    expect(resolveLocale({ cookie: "fr", acceptLanguage: "es" })).toBe("fr");
    expect(resolveLocale({ cookie: "de", acceptLanguage: "es" })).toBe("es");
    expect(resolveLocale({})).toBe("en");
  });
});

describe("message merging", () => {
  it("builds a language over English, skipping the file's metadata", () => {
    const files = {
      en: { bugout: { a: "A", b: "B" } },
      es: { bugout: { a: "A-es" }, [META_KEY]: { machine_translated: "true" } },
      fr: { bugout: {} },
    } as Record<(typeof LANGUAGES)[number], Messages>;
    expect(buildMessages(files, "es")).toEqual({ bugout: { a: "A-es", b: "B" } });
    expect(buildMessages(files, "en")).toEqual({ bugout: { a: "A", b: "B" } });
  });

  it("never lets a string replace a branch", () => {
    const base: Messages = { bugout: { a: { b: "B" } } };
    expect(mergeMessages(base, { bugout: { a: "flat" } })).toEqual(base);
  });
});

describe("the message files", () => {
  const english = leaves(FILES.en);

  it("all live under the bugout namespace", () => {
    for (const language of LANGUAGES) {
      expect(Object.keys(FILES[language]).filter((k) => k !== META_KEY)).toEqual(["bugout"]);
    }
  });

  it.each(["es", "fr"] as const)("%s has exactly English's keys, arguments and tags", (language) => {
    const own = leaves(FILES[language]);
    expect([...own.keys()].sort()).toEqual([...english.keys()].sort());
    for (const [key, text] of english) {
      expect(argumentsOf(own.get(key) ?? ""), key).toEqual(argumentsOf(text));
      expect(tagsOf(own.get(key) ?? ""), key).toEqual(tagsOf(text));
    }
  });

  it("mark exactly the machine-translated languages", () => {
    for (const language of LANGUAGES) {
      expect(isMachineTranslated(FILES[language]), language).toBe(
        MACHINE_TRANSLATED_LANGUAGES.includes(language),
      );
    }
  });

  it("have a string for every hazard, kit item, service, source and status the screens show", () => {
    const needed = [
      ...Object.keys(HAZARDS).flatMap((h) => [`hazard.${h}.label`, `hazard.${h}.blurb`]),
      ...[...HAZARDS_WITH_GUIDANCE].map((h) => `hazard.${h}.guidance`),
      ...Object.values(ACTION_BY_HAZARD).map((a) => `action.${a}`),
      ...BASE_KIT.map((id) => `kit.base.items.${id}`),
      ...SHELTER_KIT.map((id) => `kit.shelter.items.${id}`),
      ...Object.entries(HAZARD_KITS).flatMap(([h, ids]) => ids.map((id) => `kit.hazard.${h}.${id}`)),
      ...SERVICES_AT_RISK.flatMap((id) => [`service.${id}.name`, `service.${id}.prep`]),
      ...[...KIT_SOURCES, ...SHELTER_SOURCES, ...Object.values(HAZARD_SOURCES)].map((s) => s.key),
      ...Object.keys(STATUS_INFO).flatMap((s) => [`status.${s}.label`, `status.${s}.short`]),
      ...LEVEL_GUIDE.flatMap((l) => [`level.${l}.tag`, `level.${l}.headline`, `level.${l}.body`]),
      ...Object.keys(ALERT_SEVERITY).map((s) => `severity.${s}`),
      ...["home", "rally", "person", "place"].map((k) => `kind.${k}`),
      ...["admin", "member"].map((r) => `role.${r}`),
      ...["checking", "unknown", "none", "l1", "l2", "l3"].map((s) => `map.home.${s}`),
      ...["crossesFire", "l3", "l2", "unknown", "clear"].map((r) => `map.route.result.${r}`),
    ];
    const missing = needed.filter((key) => !english.has(`bugout.${key}`));
    expect(missing).toEqual([]);
  });
});

describe("the locale cookie", () => {
  it("reads a supported locale from a cookie string", () => {
    expect(readLocaleCookie("a=1; sane_locale=es-mx; b=2")).toBe("es-MX");
    expect(readLocaleCookie("sane_locale=de")).toBeNull();
    expect(readLocaleCookie()).toBeNull();
  });

  it("sets and clears the cookie, reporting a change", () => {
    const doc = { cookie: "" };
    vi.stubGlobal("document", doc);
    vi.stubGlobal("window", { location: { protocol: "https:" } });
    expect(syncLocaleCookie("fr")).toBe(true);
    expect(doc.cookie).toContain("sane_locale=fr");
    doc.cookie = "sane_locale=fr";
    expect(syncLocaleCookie("fr")).toBe(false);
    expect(syncLocaleCookie(null)).toBe(true);
    expect(doc.cookie).toContain("Max-Age=0");
  });

  it("is sent as Accept-Language by the API client", async () => {
    vi.stubGlobal("document", { cookie: "sane_locale=es" });
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true })));
    vi.stubGlobal("fetch", fetchMock);
    await api("/api/v1/landmarks");
    const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit;
    expect((init.headers as Record<string, string>)["Accept-Language"]).toBe("es");
  });
});
