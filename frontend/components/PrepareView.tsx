"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import {
  ACTION_BY_HAZARD,
  HAZARD_SOURCES,
  HAZARDS,
  HAZARDS_WITH_GUIDANCE,
  type Source,
} from "@/lib/hazards/hazards";
import type { Zone } from "@/lib/hazards/zones";
import {
  BASE_KIT,
  HAZARD_KITS,
  KIT_SOURCES,
  SERVICES_AT_RISK,
  SHELTER_KIT,
  SHELTER_SOURCES,
} from "@/lib/hazards/kits";

type Mode = "bugout" | "shelter";

export function PrepareView({ zones }: { zones: Zone[] }) {
  const t = useTranslations("bugout");
  const [zoneId, setZoneId] = useState(zones[0]?.id ?? "");
  const [mode, setMode] = useState<Mode>("bugout");
  const [checked, setChecked] = useState<Record<string, boolean>>({});

  const zone = useMemo(
    () => zones.find((z) => z.id === zoneId) ?? zones[0],
    [zones, zoneId]
  );
  const zoneHazards = useMemo(() => zone?.hazards ?? [], [zone]);

  // Bug-out: base kit + each hazard's add-on. Shelter: the shelter kit.
  const sections = useMemo(() => {
    if (mode === "shelter") {
      return [
        {
          key: "shelter",
          title: t("kit.shelter.title"),
          items: SHELTER_KIT.map((id) => t(`kit.shelter.items.${id}`)),
        },
      ];
    }
    const out: { key: string; title: string; items: string[] }[] = [
      {
        key: "base",
        title: t("kit.base.title"),
        items: BASE_KIT.map((id) => t(`kit.base.items.${id}`)),
      },
    ];
    for (const h of zoneHazards) {
      out.push({
        key: h,
        title: t("prepare.addOns", { icon: HAZARDS[h].icon, hazard: t(`hazard.${h}.label`) }),
        items: HAZARD_KITS[h].map((id) => t(`kit.hazard.${h}.${id}`)),
      });
    }
    return out;
  }, [zoneHazards, mode, t]);

  // "Depends" guidance for hazards whose response is event/zone-specific.
  const dependsNotes = useMemo(
    () =>
      zoneHazards
        .filter((h) => ACTION_BY_HAZARD[h] === "either" && HAZARDS_WITH_GUIDANCE.has(h))
        .map((h) => ({ h, text: t(`hazard.${h}.guidance`) })),
    [zoneHazards, t]
  );

  // Reputable sources for whatever lists are on screen (deduped).
  const sources = useMemo(() => {
    const list: Source[] =
      mode === "shelter"
        ? [...SHELTER_SOURCES, ...KIT_SOURCES]
        : [...KIT_SOURCES, ...zoneHazards.map((h) => HAZARD_SOURCES[h])];
    const seen = new Set<string>();
    return list.filter((s) => (seen.has(s.url) ? false : (seen.add(s.url), true)));
  }, [mode, zoneHazards]);

  const total = sections.reduce((n, s) => n + s.items.length, 0);
  const done = Object.values(checked).filter(Boolean).length;

  function toggle(key: string) {
    setChecked((c) => ({ ...c, [key]: !c[key] }));
  }

  return (
    <main className="mx-auto min-h-screen max-w-3xl p-4 sm:p-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-brand-700">{t("prepare.title")}</h1>
          <p className="text-sm text-gray-500">{t(`prepare.intro.${mode}`)}</p>
        </div>
        <Link
          href="/map"
          className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm hover:bg-gray-50"
        >
          {t("common.backToMap")}
        </Link>
      </header>

      {/* Mode toggle */}
      <div className="mt-3 inline-flex rounded-lg border border-gray-300 p-0.5">
        {(["bugout", "shelter"] as Mode[]).map((m) => (
          <button
            key={m}
            onClick={() => setMode(m)}
            className={
              "rounded-md px-3 py-1.5 text-sm font-medium " +
              (mode === m ? "bg-brand-600 text-white" : "text-gray-600 hover:bg-gray-100")
            }
          >
            {t(`prepare.mode.${m}`)}
          </button>
        ))}
      </div>

      {/* Zone picker */}
      <div className="mt-4 flex flex-wrap gap-1.5">
        {zones.map((z) => (
          <button
            key={z.id}
            onClick={() => setZoneId(z.id)}
            className={
              "rounded-full px-3 py-1 text-sm " +
              (z.id === zoneId
                ? "bg-brand-600 text-white"
                : "bg-gray-100 text-gray-700 hover:bg-gray-200")
            }
          >
            {z.label}
            <span className="ml-1 text-xs opacity-80">{z.region}</span>
          </button>
        ))}
      </div>

      {/* Hazard profile */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {zone ? t("prepare.zoneHazards", { zone: zone.label }) : t("prepare.hazards")}
        </span>
        {zoneHazards.map((h) => (
          <span
            key={h}
            className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-white"
            style={{ background: HAZARDS[h].color }}
            title={t(`hazard.${h}.blurb`)}
          >
            {HAZARDS[h].icon} {t(`hazard.${h}.label`)}
            <span className="ml-0.5 rounded bg-black/25 px-1 text-[10px]">
              {t(`action.${ACTION_BY_HAZARD[h]}`)}
            </span>
          </span>
        ))}
      </div>

      {dependsNotes.length ? (
        <div className="mt-3 space-y-1.5">
          {dependsNotes.map((n) => (
            <div
              key={n.h}
              className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[12px] text-amber-900"
            >
              <b>
                {t("prepare.stayOrGo", { icon: HAZARDS[n.h].icon, hazard: t(`hazard.${n.h}.label`) })}
              </b>{" "}
              {n.text}
            </div>
          ))}
        </div>
      ) : null}

      {/* Progress */}
      <div className="mt-4 flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-200">
          <div
            className="h-full bg-accent-500 transition-all"
            style={{ width: `${total ? (done / total) * 100 : 0}%` }}
          />
        </div>
        <span className="text-xs text-gray-500">
          {t("prepare.packed", { done, total })}
        </span>
        <button
          onClick={() => window.print()}
          className="rounded-md border border-gray-300 px-2.5 py-1 text-xs hover:bg-gray-50"
        >
          {t("prepare.print")}
        </button>
      </div>

      {/* Kit sections */}
      <div className="mt-4 space-y-5">
        {sections.map((s) => (
          <section key={s.key}>
            <h2 className="text-sm font-bold text-gray-800">{s.title}</h2>
            <ul className="mt-2 space-y-1">
              {s.items.map((item, i) => {
                const key = `${s.key}:${i}`;
                return (
                  <li key={key}>
                    <label className="flex cursor-pointer items-start gap-2 rounded-md p-1.5 text-sm hover:bg-gray-50">
                      <input
                        type="checkbox"
                        checked={!!checked[key]}
                        onChange={() => toggle(key)}
                        className="mt-0.5"
                      />
                      <span className={checked[key] ? "text-gray-500 line-through" : ""}>
                        {item}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>

      {mode === "shelter" ? (
        <section className="mt-6">
          <h2 className="text-sm font-bold text-gray-800">{t("prepare.services.title")}</h2>
          <p className="text-[12px] text-gray-500">{t("prepare.services.intro")}</p>
          <ul className="mt-2 divide-y divide-gray-100">
            {SERVICES_AT_RISK.map((id) => (
              <li key={id} className="py-2">
                <div className="text-sm font-medium text-gray-800">{t(`service.${id}.name`)}</div>
                <div className="text-[12px] text-gray-600">{t(`service.${id}.prep`)}</div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="mt-6 border-t border-gray-100 pt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("prepare.sources")}
        </h3>
        <ul className="mt-1 space-y-0.5">
          {sources.map((s) => (
            <li key={s.url}>
              <a
                href={s.url}
                target="_blank"
                rel="noopener"
                className="text-[12px] text-brand-600 hover:underline"
              >
                {t(s.key)}
              </a>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-gray-500">
          {t("prepare.footer")}
        </p>
      </section>
    </main>
  );
}
