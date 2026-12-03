"use client";

import "leaflet/dist/leaflet.css";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  LEVEL_GUIDE,
  MAP_DEFAULT,
  STATUS_INFO,
  type ZoneStatus,
} from "@/lib/firetracker/sources";
import type { FC } from "@/lib/geojson";
import { alertsAt, mapData } from "@/lib/api/hazards";
import {
  checkRouteDanger,
  createLandmark,
  deleteLandmark,
  landmarkStatuses,
  type Landmark,
  type LandmarkStatuses,
  type LandmarkKind,
  type RouteDanger,
} from "@/lib/api/landmarks";
import { geocode, type GeoCandidate } from "@/lib/api/geo";
import { severityColor, type AlertSummary } from "@/lib/hazards/alerts";
import type { Zone } from "@/lib/hazards/zones";
import { LAYER_ID, findLayer, type MapLayers } from "@/lib/maps/layers";
import { circleOptions, pathOptions } from "@/lib/maps/style";
import { ACTION_BY_HAZARD, HAZARDS } from "@/lib/hazards/hazards";

const ACTION_BADGE: Record<string, string> = {
  evacuate: "Go",
  shelter: "Stay",
  either: "Depends",
};

/* eslint-disable @typescript-eslint/no-explicit-any */
type Leaflet = any;

type MapData = { evacZones: FC; firePerimeters: FC; fireLocations: FC };

const EMPTY_FC: FC = { type: "FeatureCollection", features: [] };

// Popups are HTML strings, and landmark and zone names come from people and feeds.
function esc(text: unknown): string {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Data older than this is flagged as stale next to its timestamp.
const STALE_AFTER_MS = 15 * 60_000;

function ageText(fetchedAt: Date, now: number): string {
  const mins = Math.max(0, Math.round((now - fetchedAt.getTime()) / 60_000));
  const clock = fetchedAt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `data as of ${clock} (${mins < 1 ? "just now" : `${mins} min ago`})`;
}
const KIND_GLYPH: Record<LandmarkKind, string> = {
  home: "🏠",
  rally: "★",
  person: "👤",
  place: "•",
};

export function MapView({
  initialLandmarks,
  currentUserId,
  isAdmin,
  zones,
  mapLayers,
  demoReset = null,
}: {
  initialLandmarks: Landmark[];
  currentUserId: string;
  isAdmin: boolean;
  /** Zones of concern, from GET /api/v1/zones. */
  zones: Zone[];
  /** Base map and layer styles, from GET /api/v1/map-layers (Sane's maps plugin). */
  mapLayers: MapLayers;
  /** Demo sites only: how often Sane's job worker resets the data. */
  demoReset?: string | null;
}) {
  const mapRef = useRef<Leaflet>(null);
  const LRef = useRef<Leaflet>(null);
  const fireLayerRef = useRef<Leaflet>(null);
  const evacLayerRef = useRef<Leaflet>(null);
  const placeLayerRef = useRef<Leaflet>(null);
  const routeLayerRef = useRef<Leaflet>(null);
  const alertLayerRef = useRef<Leaflet>(null);
  const placingRef = useRef(false);
  const roRef = useRef<ResizeObserver | null>(null);
  const alertTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const geoInputRef = useRef<HTMLInputElement>(null);

  const [landmarks, setLandmarks] = useState<Landmark[]>(initialLandmarks);
  const [data, setData] = useState<MapData | null>(null);
  const [fetchedAt, setFetchedAt] = useState<Date | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [errors, setErrors] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [overlays, setOverlays] = useState({ fire: true, evac: true, alerts: true });
  const [alerts, setAlerts] = useState<AlertSummary[]>([]);
  const [alertGeo, setAlertGeo] = useState<FC>(EMPTY_FC);
  const [activeZoneId, setActiveZoneId] = useState(zones[0]?.id ?? "");
  const activeZone: Zone | undefined = zones.find((z) => z.id === activeZoneId) ?? zones[0];

  // How each overlay is drawn: the layers the backend registered on Sane's maps plugin.
  const evacLayer = findLayer(mapLayers.layers, LAYER_ID.evacZones, "fill", STATUS_INFO.none.color);
  const perimeterLayer = findLayer(mapLayers.layers, LAYER_ID.firePerimeters, "fill", "#b23b3b");
  const locationLayer = findLayer(mapLayers.layers, LAYER_ID.fireLocations, "circle", "#d7263d");
  const [panelOpen, setPanelOpen] = useState(true);

  // Collapse the details panel by default on small screens (map owns the view).
  useEffect(() => {
    if (typeof window !== "undefined") setPanelOpen(window.innerWidth >= 640);
  }, []);

  const [placing, setPlacing] = useState(false);
  const [pending, setPending] = useState<{ lat: number; lng: number } | null>(null);
  const [form, setForm] = useState<{
    name: string;
    kind: LandmarkKind;
    shared: boolean;
  }>({ name: "", kind: "place", shared: isAdmin });

  // Address lookup
  const [geoQuery, setGeoQuery] = useState("");
  const [geoResults, setGeoResults] = useState<GeoCandidate[]>([]);
  const [geoBusy, setGeoBusy] = useState(false);

  const [routeFrom, setRouteFrom] = useState("");
  const [routeTo, setRouteTo] = useState("");
  const [route, setRoute] = useState<RouteDanger | null>(null);
  const [routeBusy, setRouteBusy] = useState(false);

  // ---- init map (browser only) ----
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const L = (await import("leaflet")).default;
      if (cancelled || mapRef.current) return;
      LRef.current = L;
      // Open on the user's home when they have one; that's the first question.
      const firstHome = initialLandmarks.find((l) => l.kind === "home");
      const map = L.map("ft-map", { zoomControl: true }).setView(
        firstHome ? [firstHome.lat, firstHome.lng] : [MAP_DEFAULT.lat, MAP_DEFAULT.lng],
        firstHome ? 12 : MAP_DEFAULT.zoom
      );
      // Base map tiles as the maps plugin is configured (MAPS_TILE_URL).
      L.tileLayer(mapLayers.tiles.url, {
        maxZoom: 19,
        attribution: esc(mapLayers.tiles.attribution),
      }).addTo(map);
      alertLayerRef.current = L.layerGroup().addTo(map);
      fireLayerRef.current = L.layerGroup().addTo(map);
      evacLayerRef.current = L.layerGroup().addTo(map);
      placeLayerRef.current = L.layerGroup().addTo(map);
      routeLayerRef.current = L.layerGroup().addTo(map);
      map.on("click", (e: any) => {
        if (!placingRef.current) return;
        setPending({ lat: e.latlng.lat, lng: e.latlng.lng });
        setPlacing(false);
        placingRef.current = false;
      });
      mapRef.current = map;
      // Keep Leaflet correct when the container resizes (device-preview frame).
      const el = document.getElementById("ft-map");
      if (el && "ResizeObserver" in window) {
        roRef.current = new ResizeObserver(() => map.invalidateSize());
        roRef.current.observe(el);
      }
      // Fetch NWS alerts for wherever the map is centered (debounced on pan).
      const fetchAlertsForCenter = () => {
        const c = map.getCenter();
        loadAlerts(c.lat, c.lng);
      };
      fetchAlertsForCenter();
      map.on("moveend", () => {
        if (alertTimerRef.current) clearTimeout(alertTimerRef.current);
        alertTimerRef.current = setTimeout(fetchAlertsForCenter, 700);
      });
      await loadData();
    })();

    const id = setInterval(loadData, 300_000);
    const tick = setInterval(() => setNow(Date.now()), 30_000);
    return () => {
      cancelled = true;
      clearInterval(id);
      clearInterval(tick);
      if (alertTimerRef.current) clearTimeout(alertTimerRef.current);
      if (roRef.current) {
        roRef.current.disconnect();
        roRef.current = null;
      }
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadData() {
    setLoadingData(true);
    try {
      const json = await mapData();
      setData({
        evacZones: json.evacZones ?? EMPTY_FC,
        firePerimeters: json.firePerimeters ?? EMPTY_FC,
        fireLocations: json.fireLocations ?? EMPTY_FC,
      });
      setErrors(json.errors ?? []);
      setNotice(json.notice ?? null);
      // The server caches the feeds, so show when the data was fetched, not now.
      setFetchedAt(json.fetchedAt ? new Date(json.fetchedAt) : null);
      setNow(Date.now());
    } catch (e: any) {
      setErrors([`load failed: ${e.message ?? e}`]);
    } finally {
      setLoadingData(false);
    }
  }

  async function loadAlerts(lat: number, lng: number) {
    try {
      const json = await alertsAt(lat, lng);
      setAlerts(json.alerts ?? []);
      setAlertGeo(json.geojson ?? EMPTY_FC);
    } catch {
      /* alerts are best-effort */
    }
  }

  // ---- per-landmark status (graded by the backend) ----
  const [graded, setGraded] = useState<LandmarkStatuses | null>(null);
  const [gradeFailed, setGradeFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    landmarkStatuses()
      .then((r) => {
        if (!alive) return;
        setGraded(r);
        setGradeFailed(false);
      })
      .catch(() => {
        // The map still works; every place shows as "status unknown".
        if (alive) setGradeFailed(true);
      });
    return () => {
      alive = false;
    };
  }, [landmarks, data]);

  const statuses = useMemo(
    () => graded?.statuses ?? ({} as LandmarkStatuses["statuses"]),
    [graded]
  );

  /** A place's status, or null while it is still being checked. Never "none" by default. */
  function statusOf(id: string): ZoneStatus | null {
    const st = statuses[id]?.status;
    if (st) return st;
    return graded || gradeFailed ? "unknown" : null;
  }

  // ---- HOME risk (drives the top banner) ----
  type Home =
    | { has: false }
    | { has: true; status: ZoneStatus | null; zone: string | null };
  const home = useMemo<Home>(() => {
    if (!landmarks.some((l) => l.kind === "home")) return { has: false };
    if (gradeFailed) return { has: true, status: "unknown", zone: null };
    const h = graded?.home;
    if (!h || !h.has) return { has: true, status: null, zone: null }; // still checking
    return { has: true, status: h.status, zone: h.zone };
  }, [landmarks, graded, gradeFailed]);

  // ---- draw fire + evac overlays ----
  useEffect(() => {
    const L = LRef.current;
    const map = mapRef.current;
    if (!L || !map || !data) return;

    const fire = fireLayerRef.current;
    fire.clearLayers();
    if (overlays.fire) {
      L.geoJSON(data.firePerimeters, {
        style: (f: any) => pathOptions(perimeterLayer, f?.properties),
      }).addTo(fire);
      L.geoJSON(data.fireLocations, {
        pointToLayer: (f: any, ll: any) => L.circleMarker(ll, circleOptions(locationLayer, f?.properties)),
      }).addTo(fire);
    }

    const evac = evacLayerRef.current;
    evac.clearLayers();
    if (overlays.evac) {
      L.geoJSON(data.evacZones, {
        // Zone colours by level come with the layer (one list, in the backend).
        style: (f: any) => pathOptions(evacLayer, f?.properties),
        onEachFeature: (f: any, lyr: any) => {
          const lvl = f.properties?.__level;
          const status: ZoneStatus = lvl === 3 ? "l3" : lvl === 2 ? "l2" : lvl === 1 ? "l1" : "none";
          lyr.bindPopup(
            `<b>${esc(f.properties?.__name ?? "Evacuation area")}</b><br>${STATUS_INFO[status].label}`
          );
        },
      }).addTo(evac);
    }
    // The layer styles are props that don't change while the map is open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, overlays]);

  // ---- draw landmarks ----
  useEffect(() => {
    const L = LRef.current;
    const place = placeLayerRef.current;
    if (!L || !place) return;
    place.clearLayers();
    for (const lm of landmarks) {
      const st = statusOf(lm.id);
      const color = st ? STATUS_INFO[st].color : STATUS_INFO.none.color;
      // Shared (admin) landmarks get a gold ring so they read as "official".
      const shadow = lm.shared
        ? "0 0 0 3px #f2c744,0 1px 4px rgba(0,0,0,.45)"
        : "0 1px 4px rgba(0,0,0,.45)";
      L.marker([lm.lat, lm.lng], {
        // Markers are focusable; the title is what a screen reader announces.
        title: `${lm.name}: ${st ? STATUS_INFO[st].label : "checking"}`,
        alt: lm.name,
        icon: L.divIcon({
          className: "",
          iconSize: [28, 28],
          iconAnchor: [14, 14],
          html: `<div style="background:${color};width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-size:14px;border:2px solid #fff;box-shadow:${shadow}">${KIND_GLYPH[lm.kind]}</div>`,
        }),
      })
        .bindPopup(
          `<b>${esc(lm.name)}</b>${lm.shared ? " · shared" : ""}<br>${
            st ? STATUS_INFO[st].label : "Checking…"
          }${statuses[lm.id]?.zoneName ? `<br>${esc(statuses[lm.id]?.zoneName)}` : ""}`
        )
        .addTo(place);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [landmarks, statuses, graded, gradeFailed]);

  // ---- draw NWS alerts ----
  useEffect(() => {
    const L = LRef.current;
    const layer = alertLayerRef.current;
    if (!L || !layer) return;
    layer.clearLayers();
    if (!overlays.alerts) return;
    L.geoJSON(alertGeo, {
      style: (f: any) => {
        const c = severityColor(f.properties?.severity ?? "Unknown");
        return { color: c, weight: 2, fillColor: c, fillOpacity: 0.14, dashArray: "5 4" };
      },
      onEachFeature: (f: any, lyr: any) => {
        const p = f.properties ?? {};
        lyr.bindPopup(`<b>${esc(p.event ?? "Alert")}</b><br>${esc(p.headline ?? p.areaDesc ?? "")}`);
      },
    }).addTo(layer);
  }, [alertGeo, overlays.alerts]);

  // ---- actions ----
  async function runGeocode(e: FormEvent) {
    e.preventDefault();
    if (geoQuery.trim().length < 3) return;
    setGeoBusy(true);
    setGeoResults([]);
    try {
      setGeoResults(await geocode(geoQuery.trim()));
    } catch (e: any) {
      setErrors([`address lookup failed: ${e.message ?? e}`]);
    } finally {
      setGeoBusy(false);
    }
  }

  function pickGeo(c: GeoCandidate) {
    setPending({ lat: c.lat, lng: c.lng });
    setForm((f) => ({ ...f, name: c.label.split(",")[0] }));
    setGeoResults([]);
    setGeoQuery("");
    if (mapRef.current) mapRef.current.setView([c.lat, c.lng], 14);
  }

  async function addLandmark(e: FormEvent) {
    e.preventDefault();
    if (!pending || !form.name.trim()) return;
    try {
      const created = await createLandmark({
        name: form.name.trim(),
        kind: form.kind,
        lat: pending.lat,
        lng: pending.lng,
        shared: isAdmin ? form.shared : false,
      });
      setLandmarks((xs) => [...xs, created]);
      setPending(null);
      setForm({ name: "", kind: "place", shared: isAdmin });
    } catch (e: any) {
      setErrors([`add failed: ${e.message ?? e}`]);
    }
  }

  async function removeLandmark(id: string) {
    try {
      await deleteLandmark(id);
      setLandmarks((xs) => xs.filter((x) => x.id !== id));
    } catch (e: any) {
      setErrors([`delete failed: ${e.message ?? e}`]);
    }
  }

  async function runRoute() {
    if (!routeFrom || !routeTo || routeFrom === routeTo) return;
    setRouteBusy(true);
    setRoute(null);
    try {
      const r = await checkRouteDanger(routeFrom, routeTo);
      setRoute(r);
      const L = LRef.current;
      const layer = routeLayerRef.current;
      if (L && layer) {
        layer.clearLayers();
        const color =
          r.worst === "l3"
            ? "#d7263d"
            : r.worst === "l2"
              ? "#e8821e"
              : r.worst === "unknown"
                ? STATUS_INFO.unknown.color
                : "#2e8b57";
        const latlngs = r.coords.map((c) => [c[1], c[0]]);
        L.polyline(latlngs, { color, weight: 5, opacity: 0.85 }).addTo(layer);
      }
    } catch (e: any) {
      setErrors([`route check failed: ${e.message ?? e}`]);
    } finally {
      setRouteBusy(false);
    }
  }

  function startPlacing() {
    setPlacing(true);
    placingRef.current = true;
  }

  // First-run guided step: open the panel and jump straight to "set home by address".
  function startSetHome() {
    setPanelOpen(true);
    setForm((f) => ({ ...f, kind: "home" }));
    setTimeout(() => geoInputRef.current?.focus(), 60);
  }

  function selectZone(z: Zone) {
    setActiveZoneId(z.id);
    if (mapRef.current) mapRef.current.setView([z.lat, z.lng], z.zoom);
    loadAlerts(z.lat, z.lng);
  }

  const evacCount = data?.evacZones.features.length ?? 0;

  return (
    <>
      <div
        id="ft-map"
        className="absolute inset-0"
        role="region"
        aria-label="Map of evacuation zones, fires and your places. The Your places list in the panel has the same status for each place."
      />

      {/* HOME risk banner — the at-a-glance answer */}
      {home.has ? (
        <div
          role="status"
          aria-live="polite"
          className="absolute inset-x-0 top-0 z-[1300] flex flex-wrap items-center justify-center gap-x-2 px-3 py-2 text-center shadow-md"
          style={{
            // "No order" is slate, not green: Level 1 is green, and the two must not blur.
            background:
              home.status === null || home.status === "none"
                ? "#1e3a5f"
                : STATUS_INFO[home.status].color,
            color:
              home.status === null || home.status === "none"
                ? "#ffffff"
                : STATUS_INFO[home.status].textOn,
          }}
        >
          <span className="text-sm font-bold tracking-wide sm:text-base">
            {home.status === null
              ? "Checking home evacuation status…"
              : home.status === "unknown"
                ? "⚠ HOME — STATUS UNKNOWN · evacuation data didn't load"
                : home.status === "none"
                  ? "✓ HOME — No active evacuation order"
                  : home.status === "l1"
                    ? "HOME — LEVEL 1 · GET READY"
                    : home.status === "l2"
                      ? "⚠ HOME — LEVEL 2 · BE SET (ready to leave now)"
                      : "⛔ HOME — LEVEL 3 · GO NOW (leave immediately)"}
          </span>
          {home.status === "unknown" ? (
            <span className="text-xs">
              Don&apos;t read this as safe. Check Alert Spokane or local news.
            </span>
          ) : null}
          {home.zone && home.status !== "none" ? (
            <span className="text-xs opacity-90">— {home.zone}</span>
          ) : null}
        </div>
      ) : (
        <div className="absolute inset-x-0 top-0 z-[1300] flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-brand-700 px-3 py-2 text-center text-sm text-white">
          <span>
            👋 Welcome to <b>Bugout</b> — set your home to see if it&apos;s at risk.
          </span>
          <button
            onClick={startSetHome}
            className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 hover:bg-gray-100"
          >
            Set home →
          </button>
        </div>
      )}

      {notice || demoReset ? (
        <div
          role="note"
          className="absolute left-1/2 top-12 z-[1250] max-w-[calc(100vw-24px)] -translate-x-1/2 rounded-full bg-gray-900/90 px-3 py-1 text-center text-xs font-medium text-white shadow sm:top-14"
        >
          {["DEMO", notice, demoReset].filter(Boolean).join(" · ")}
        </div>
      ) : null}

      {placing ? (
        <div className="absolute left-1/2 top-16 z-[1200] -translate-x-1/2 rounded-full bg-brand-600 px-4 py-1.5 text-sm text-white shadow">
          Tap the map to drop the new landmark…
        </div>
      ) : null}

      {panelOpen ? (
      <aside className="absolute right-3 top-14 z-[1100] flex max-h-[calc(100vh-72px)] w-[340px] max-w-[calc(100vw-24px)] flex-col overflow-auto rounded-2xl bg-white/97 p-4 shadow-2xl">
        <button
          onClick={() => setPanelOpen(false)}
          aria-label="Hide panel"
          className="absolute right-2 top-2 z-10 rounded-full px-2 py-0.5 text-gray-500 hover:bg-gray-100 hover:text-gray-700"
        >
          ✕
        </button>
        <header>
          <h1 className="text-lg font-bold text-brand-700">Bugout</h1>
          <div className="mb-1 mt-0.5 h-[3px] w-8 rounded-full bg-accent-400" />
          <p className="text-xs leading-snug text-gray-500">
            Planning aid — <b>not</b> an official alert. Trust Alert Spokane /
            CodeRed &amp; Watch Duty for life-safety.
          </p>
          <Link
            href="/prepare"
            className="mt-1 inline-block text-xs font-medium text-accent-600 hover:underline"
          >
            🎒 Preparedness — kits &amp; zones →
          </Link>
        </header>

        {/* Active zone profile */}
        {activeZone ? (
        <section className="mt-3">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            Zone — {activeZone.label}, {activeZone.region}
          </h2>
          <div className="mt-2 flex flex-wrap gap-1">
            {activeZone.hazards.map((h) => (
              <span
                key={h}
                className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-white"
                style={{ background: HAZARDS[h].color }}
                title={HAZARDS[h].blurb}
              >
                {HAZARDS[h].icon} {HAZARDS[h].label}
                <span className="ml-0.5 rounded bg-white/25 px-1 text-[10px]">
                  {ACTION_BADGE[ACTION_BY_HAZARD[h]]}
                </span>
              </span>
            ))}
          </div>
        </section>
        ) : null}

        {/* Active alerts (NWS) */}
        <section className="mt-3">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            Active alerts <span className="text-gray-500">(NWS)</span>
          </h2>
          {alerts.length === 0 ? (
            <p className="mt-1 text-xs text-gray-500">
              No active alerts for this area.
            </p>
          ) : (
            <ul className="mt-2 space-y-1">
              {alerts.slice(0, 8).map((a) => (
                <li key={a.id} className="flex items-start gap-2 text-sm">
                  <span
                    aria-hidden="true"
                    className="mt-1 inline-block h-2.5 w-2.5 flex-none rounded-full"
                    style={{ background: severityColor(a.severity) }}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="font-medium">{a.event}</span>{" "}
                    <span className="text-xs text-gray-600">({a.severity})</span>
                    <span className="block truncate text-xs text-gray-500">
                      {a.areaDesc}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
          <a
            href="https://www.weather.gov"
            target="_blank"
            rel="noopener"
            className="mt-1 inline-block text-xs text-gray-500 underline"
          >
            Source: NWS / NOAA (api.weather.gov)
          </a>
        </section>

        {/* Your places */}
        <section className="mt-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
              Your places
            </h2>
            <button
              onClick={startPlacing}
              className="rounded-md bg-brand-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-brand-700"
            >
              + Tap map
            </button>
          </div>

          {/* Add by address */}
          <form onSubmit={runGeocode} className="mt-2 flex gap-1.5">
            <input
              ref={geoInputRef}
              value={geoQuery}
              onChange={(e) => setGeoQuery(e.target.value)}
              placeholder="Look up an address…"
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            />
            <button
              type="submit"
              disabled={geoBusy}
              className="rounded-md border border-gray-300 px-2.5 py-1.5 text-sm hover:bg-gray-50 disabled:opacity-50"
            >
              {geoBusy ? "…" : "Find"}
            </button>
          </form>
          {geoResults.length ? (
            <ul className="mt-1 max-h-40 overflow-auto rounded-md border border-gray-200">
              {geoResults.map((c, i) => (
                <li key={i} className="border-b border-gray-100 last:border-0">
                  <button
                    onClick={() => pickGeo(c)}
                    className="block w-full px-2 py-1.5 text-left text-xs leading-snug hover:bg-brand-50"
                  >
                    {c.label}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          {landmarks.length === 0 ? (
            <p className="mt-2 text-xs text-gray-500">
              No places yet. Search an address above (or tap the map) to drop your
              home, rally points, and people.
            </p>
          ) : (
            <ul className="mt-2 space-y-1.5">
              {landmarks.map((lm) => {
                const st = statusOf(lm.id);
                const canManage =
                  lm.userId === currentUserId || (lm.shared && isAdmin);
                return (
                  <li key={lm.id} className="flex items-center gap-2 text-sm">
                    <span
                      aria-hidden="true"
                      className="inline-block h-3 w-3 flex-none rounded-full"
                      style={{ background: st ? STATUS_INFO[st].color : STATUS_INFO.none.color }}
                    />
                    <span aria-hidden="true" className="flex-none text-base leading-none">
                      {KIND_GLYPH[lm.kind]}
                    </span>
                    <span className="min-w-0 flex-1 truncate">
                      {lm.name}
                      {lm.shared ? (
                        <span
                          className="ml-1 align-middle text-xs text-amber-500"
                          title="Shared (admin) — shown on everyone's map"
                        >
                          ★
                        </span>
                      ) : null}
                    </span>
                    <span
                      className="flex-none text-xs"
                      style={{ color: st ? STATUS_INFO[st].ink : STATUS_INFO.none.ink }}
                    >
                      {st ? STATUS_INFO[st].label.replace(/ —.*/, "") : "Checking…"}
                    </span>
                    {canManage ? (
                      <button
                        onClick={() => removeLandmark(lm.id)}
                        className="flex-none rounded p-1 text-sm leading-none text-gray-500 hover:bg-gray-100 hover:text-red-600"
                        aria-label={`Delete ${lm.name}`}
                      >
                        ✕
                      </button>
                    ) : (
                      <span className="flex-none w-3" />
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {pending ? (
            <form
              onSubmit={addLandmark}
              className="mt-2 space-y-2 rounded-lg border border-gray-200 p-2"
            >
              <div className="text-xs text-gray-500">
                New point @ {pending.lat.toFixed(4)}, {pending.lng.toFixed(4)}
              </div>
              <input
                autoFocus
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Name (e.g. Home, Rally 1)"
                className="w-full rounded-md border border-gray-300 px-2 py-1.5 text-sm"
              />
              {isAdmin ? (
                <label className="flex items-center gap-1.5 text-xs text-gray-600">
                  <input
                    type="checkbox"
                    checked={form.shared}
                    onChange={(e) =>
                      setForm({ ...form, shared: e.target.checked })
                    }
                  />
                  <span className="text-amber-600">★</span> Shared — show on
                  everyone&apos;s map (permanent)
                </label>
              ) : null}
              <div className="flex gap-2">
                <select
                  aria-label="Kind of place"
                  value={form.kind}
                  onChange={(e) =>
                    setForm({ ...form, kind: e.target.value as LandmarkKind })
                  }
                  className="flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
                >
                  <option value="home">Home</option>
                  <option value="rally">Rally point</option>
                  <option value="person">Person</option>
                  <option value="place">Place</option>
                </select>
                <button
                  type="submit"
                  className="rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
                >
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => setPending(null)}
                  className="rounded-md border border-gray-300 px-2 py-1.5 text-sm"
                >
                  ✕
                </button>
              </div>
            </form>
          ) : null}
        </section>

        {/* Overlays */}
        <section className="mt-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            Layers
          </h2>
          <label className="mt-2 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={overlays.fire}
              onChange={(e) => setOverlays({ ...overlays, fire: e.target.checked })}
            />
            <span
              className="inline-block h-3 w-3 rounded-sm"
              style={{ background: perimeterLayer.style.color }}
            />
            Active fire <span className="text-gray-500">(NIFC / FIRMS)</span>
          </label>
          <label className="mt-1 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={overlays.evac}
              onChange={(e) => setOverlays({ ...overlays, evac: e.target.checked })}
            />
            <span className="inline-flex h-3 w-3 overflow-hidden rounded-sm" aria-hidden>
              {(evacLayer.legend.length
                ? evacLayer.legend.map((e) => e.color)
                : [evacLayer.style.color]
              ).map((c) => (
                <span key={c} className="h-full flex-1" style={{ background: c }} />
              ))}
            </span>
            Evacuation zones <span className="text-gray-500">(SREC, official)</span>
          </label>
          <label className="mt-1 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={overlays.alerts}
              onChange={(e) => setOverlays({ ...overlays, alerts: e.target.checked })}
            />
            <span className="inline-block h-3 w-3 rounded-sm border border-dashed border-[#d7263d] bg-[#d7263d]/20" />
            NWS alerts{" "}
            <span className="text-gray-500">(dashed; hurricane, tornado, winter…)</span>
          </label>
          {overlays.evac && evacCount === 0 ? (
            <p className="mt-1 text-xs text-gray-500">
              No evacuation zones published right now — SREC posts them when an
              order is active.
            </p>
          ) : null}
        </section>

        {/* Route danger — only useful with 2+ places */}
        {landmarks.length >= 2 ? (
        <section className="mt-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            Danger between two points
          </h2>
          <p className="mt-1 text-xs leading-snug text-gray-500">
            Checks the path for fire perimeters &amp; active Level 2/3 zones. With an
            OpenRouteService key it follows real <b>driving roads</b>; without one it&apos;s
            a straight line (as-the-crow-flies / line of fire) — <b>not</b> a drivable route.
          </p>
          <div className="mt-2 flex items-center gap-2">
            <select
              aria-label="Route from"
              value={routeFrom}
              onChange={(e) => setRouteFrom(e.target.value)}
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            >
              <option value="">From…</option>
              {landmarks.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
            <span className="text-gray-500">→</span>
            <select
              aria-label="Route to"
              value={routeTo}
              onChange={(e) => setRouteTo(e.target.value)}
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            >
              <option value="">To…</option>
              {landmarks.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={runRoute}
            disabled={routeBusy || !routeFrom || !routeTo}
            className="mt-2 w-full rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {routeBusy ? "Checking route…" : "Check the way out"}
          </button>
          {route ? (
            <div
              className="mt-2 rounded-lg p-2 text-sm"
              role="status"
              style={{
                background:
                  route.crossesFire || route.worst === "l3"
                    ? "#fdecee"
                    : route.worst === "l2" || route.worst === "unknown"
                      ? "#fdf1e3"
                      : "#eef7f0",
              }}
            >
              <b>
                {route.crossesFire
                  ? "⚠️ Route crosses a fire perimeter"
                  : route.worst === "l3"
                    ? "⚠️ Route passes a Level 3 (Go) zone"
                    : route.worst === "l2"
                      ? "Caution: route passes a Level 2 (Set) zone"
                      : route.worst === "unknown"
                        ? "⚠ Can't confirm this route is clear"
                        : "✓ Route looks clear of active danger"}
              </b>
              {route.missingLayers.length ? (
                <div className="mt-0.5 text-xs text-gray-700">
                  Some hazard data didn&apos;t load (
                  {route.missingLayers
                    .map((l) => (l === "evacZones" ? "evacuation zones" : "fire perimeters"))
                    .join(", ")}
                  ), so this check is incomplete.
                </div>
              ) : null}
              <div className="mt-0.5 text-xs text-gray-600">
                {route.mode === "driving"
                  ? "Driving route"
                  : "⚠ Straight line — NOT a drivable route (crow-flies / line of fire)"}
                {route.distanceMiles != null
                  ? ` · ${route.distanceMiles.toFixed(1)} mi${route.mode === "driving" ? "" : " direct"}`
                  : ""}
                {route.durationMin != null
                  ? ` · ${Math.round(route.durationMin)} min drive`
                  : ""}
              </div>
              {route.activeEvacZones.length ? (
                <div className="mt-0.5 text-xs text-gray-600">
                  Through: {route.activeEvacZones.join(", ")}
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
        ) : null}

        {/* Level guide (collapsible to reduce first-run clutter) */}
        <details className="mt-4">
          <summary className="cursor-pointer list-none text-xs font-semibold uppercase tracking-wide text-gray-500">
            What the levels mean
          </summary>
          <div className="mt-2 space-y-1.5">
            {LEVEL_GUIDE.map((lv) => (
              <div
                key={lv.tag}
                className="rounded-lg border-l-4 bg-gray-50 p-2"
                style={{ borderColor: STATUS_INFO[lv.status].color }}
              >
                <div className="flex items-baseline gap-2">
                  <span
                    className="rounded px-1.5 py-0.5 text-xs font-bold"
                    style={{
                      background: STATUS_INFO[lv.status].color,
                      color: STATUS_INFO[lv.status].textOn,
                    }}
                  >
                    {lv.tag}
                  </span>
                  <span
                    className="text-sm font-bold"
                    style={{ color: STATUS_INFO[lv.status].ink }}
                  >
                    {lv.headline}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-snug text-gray-600">{lv.body}</p>
              </div>
            ))}
          </div>
          <p className="mt-1 text-xs text-gray-500">
            Adapted from{" "}
            <a
              className="underline"
              target="_blank"
              rel="noopener"
              href="https://www.spokanecounty.gov/DocumentCenter/View/27197/Evacuation-Levels-Guidelines"
            >
              Spokane County’s official Ready, Set, Go! guidance
            </a>
            .
          </p>
        </details>

        <footer className="mt-4 border-t border-gray-100 pt-2">
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                loadData();
                const c = mapRef.current?.getCenter();
                if (c) loadAlerts(c.lat, c.lng);
              }}
              className="rounded-md border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50"
            >
              Refresh
            </button>
            <span
              className="text-xs"
              style={{
                color:
                  fetchedAt && now - fetchedAt.getTime() > STALE_AFTER_MS
                    ? STATUS_INFO.unknown.ink
                    : "#4b5563",
              }}
            >
              {loadingData
                ? "updating…"
                : fetchedAt
                  ? ageText(fetchedAt, now) +
                    (now - fetchedAt.getTime() > STALE_AFTER_MS ? " · stale" : "")
                  : ""}
            </span>
          </div>
          {errors.length ? (
            <p role="alert" className="mt-1 whitespace-pre-wrap text-xs text-red-700">
              {errors.join("\n")}
            </p>
          ) : null}
          <p className="mt-2 text-xs leading-snug text-gray-500">
            Zones: Spokane Regional Emergency Communications (official vector
            service). Fire: NIFC WFIGS.{" "}
            <a
              className="underline"
              target="_blank"
              rel="noopener"
              href="https://srec911.maps.arcgis.com/apps/instant/lookup/index.html?appid=337af083184c474d9d9181bb44f957b0"
            >
              Official SREC map
            </a>
          </p>
        </footer>
      </aside>
      ) : null}

      {!panelOpen ? (
        <button
          onClick={() => setPanelOpen(true)}
          className="absolute right-3 top-14 z-[1100] rounded-full bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white shadow-lg hover:bg-brand-700"
        >
          ☰ Details
        </button>
      ) : null}

      {/* Zone selector (bottom bar) */}
      <div className="absolute bottom-3 left-3 right-3 z-[1050] flex items-center gap-1.5 overflow-x-auto rounded-full bg-white/95 px-2 py-1.5 shadow-lg sm:right-[356px]">
        <span className="flex-none px-1 text-xs font-semibold uppercase tracking-wide text-gray-500">
          Zones
        </span>
        {zones.map((z) => (
          <button
            key={z.id}
            onClick={() => selectZone(z)}
            className={
              "flex-none whitespace-nowrap rounded-full px-3 py-1.5 text-xs " +
              (z.id === activeZoneId
                ? "bg-brand-600 text-white"
                : "bg-gray-100 text-gray-700 hover:bg-gray-200")
            }
          >
            {z.label} <span className="opacity-70">{z.region}</span>
          </button>
        ))}
      </div>
    </>
  );
}
