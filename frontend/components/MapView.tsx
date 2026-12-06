"use client";

import "leaflet/dist/leaflet.css";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useFormatter, useTranslations } from "next-intl";
import {
  LEVEL_GUIDE,
  MAP_DEFAULT,
  STATUS_INFO,
  type ZoneStatus,
} from "@/lib/firetracker/sources";
import type { FC } from "@/lib/geojson";
import { alertsAt, mapData, type LayerView, type MapData as MapDataBody } from "@/lib/api/hazards";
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
import { ALERT_SEVERITY, severityColor, type AlertSummary } from "@/lib/hazards/alerts";
import type { Zone } from "@/lib/hazards/zones";
import { LAYER_ID, findLayer, type MapLayers } from "@/lib/maps/layers";
import { circleOptions, pathOptions } from "@/lib/maps/style";
import { ACTION_BY_HAZARD, HAZARDS } from "@/lib/hazards/hazards";
import { browserTimeZone } from "@/lib/i18n/format";
import { advance, replayClock, REPLAY_TICK_MS, REPLAY_TIME_ZONE } from "@/lib/replay";
import { isMember, type Viewer } from "@/lib/viewer";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Leaflet = any;

type MapData = {
  evacZones: FC;
  firePerimeters: FC;
  fireLocations: FC;
  simulation: MapDataBody["simulation"];
  replay: MapDataBody["replay"];
};

const EMPTY_FC: FC = { type: "FeatureCollection", features: [] };

// The demo strip's buttons: a pill for the views, a round one for the replay's controls.
const STRIP_BUTTON =
  "shrink-0 rounded-full border border-white/70 px-2.5 py-0.5 font-semibold hover:bg-white hover:text-gray-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white";
const REPLAY_BUTTON =
  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-white/70 text-[11px] leading-none hover:bg-white hover:text-gray-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white";

// Popups are HTML strings, and landmark and zone names come from people and feeds.
function esc(text: unknown): string {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// OpenStreetMap's licence (ODbL) asks for a link to its copyright page beside
// the credit, so the plugin's plain-text credit gets one here.
const OSM_CREDIT = "OpenStreetMap contributors";
function tileAttribution(text: string): string {
  return esc(text).replace(
    OSM_CREDIT,
    `<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">${OSM_CREDIT}</a>`
  );
}

// Data older than this is flagged as stale next to its timestamp.
const STALE_AFTER_MS = 15 * 60_000;

const SEVERITIES = new Set(Object.keys(ALERT_SEVERITY));

// Map layers the backend names in its errors; each has `bugout.map.layers.name.<layer>`.
const LAYER_NAMES = new Set(["evacZones", "firePerimeters", "fireLocations"]);

/**
 * A problem to show under the panel. Kept as data, not text, so it reads in
 * whatever language the screen is in when it is shown.
 */
type ErrorLine =
  | { kind: "load" | "lookup" | "add" | "delete" | "route"; message: string }
  | { kind: "layer"; layer: string; detail: string };

/** The backend's map-data errors read `"<layer>: <detail>"`. */
function layerError(text: string): ErrorLine {
  const at = text.indexOf(": ");
  return at < 0
    ? { kind: "layer", layer: text, detail: "" }
    : { kind: "layer", layer: text.slice(0, at), detail: text.slice(at + 2) };
}
const KINDS: LandmarkKind[] = ["home", "rally", "person", "place"];
const KIND_GLYPH: Record<LandmarkKind, string> = {
  home: "🏠",
  rally: "★",
  person: "👤",
  place: "•",
};

export function MapView({
  initialLandmarks,
  viewer,
  zones,
  mapLayers,
  demoReset = null,
}: {
  initialLandmarks: Landmark[];
  /**
   * A member, or a guest browsing the public layers. A guest's map makes no
   * personal API calls (landmarks, status, address lookup, route check) and
   * asks them to sign in where those features would be.
   */
  viewer: Viewer;
  /** Zones of concern, from GET /api/v1/zones. */
  zones: Zone[];
  /** Base map and layer styles, from GET /api/v1/map-layers (Sane's maps plugin). */
  mapLayers: MapLayers;
  /** Demo sites only: how often Sane's job worker resets the data. */
  demoReset?: string | null;
}) {
  const t = useTranslations("bugout");
  const format = useFormatter();
  const member = isMember(viewer);
  const currentUserId = member ? viewer.userId : null;
  const isAdmin = member && viewer.isAdmin;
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
  // Demo sites: the live layers first; Simulate swaps in a made-up fire placed
  // around the visitor's home (or a fixed public place), and Replay steps
  // through the real August 2026 fire. The refs are what the timers read, so a
  // refresh never brings the other view (or another step) back.
  const canSimulate = mapLayers.simulate === true;
  const [view, setView] = useState<LayerView>("live");
  const viewRef = useRef<LayerView>("live");
  // The Replay view: the step on the map, and how far the clock has run toward the next.
  const stepRef = useRef(0);
  const [replayAt, setReplayAt] = useState({ step: 0, progress: 0 });
  const [replayPlaying, setReplayPlaying] = useState(false);
  const loadSeqRef = useRef(0);
  const fitNextRef = useRef(false);
  // The thin demo strip above the alert banner pushes the rest down.
  const demoStrip = canSimulate || demoReset !== null;
  const [data, setData] = useState<MapData | null>(null);
  const [fetchedAt, setFetchedAt] = useState<Date | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [errors, setErrors] = useState<ErrorLine[]>([]);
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
        attribution: tileAttribution(mapLayers.tiles.attribution),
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
    const seq = ++loadSeqRef.current;
    const asked = viewRef.current;
    setLoadingData(true);
    try {
      const json = await mapData(asked, stepRef.current);
      // A later load (the view was switched meanwhile) wins.
      if (seq !== loadSeqRef.current) return;
      setData({
        evacZones: json.evacZones ?? EMPTY_FC,
        firePerimeters: json.firePerimeters ?? EMPTY_FC,
        fireLocations: json.fireLocations ?? EMPTY_FC,
        simulation: json.simulation ?? null,
        replay: json.replay ?? null,
      });
      if (fitNextRef.current && asked === "simulated") {
        fitNextRef.current = false;
        fitToFire(json.evacZones ?? EMPTY_FC);
      }
      if (fitNextRef.current && asked === "replay") {
        // The first step has no rings yet: centre on where the fire started.
        fitNextRef.current = false;
        const start = json.fireLocations?.features?.[0]?.geometry as any;
        if (start?.type === "Point" && mapRef.current) {
          mapRef.current.setView([start.coordinates[1], start.coordinates[0]], 12);
        }
      }
      setErrors((json.errors ?? []).map(layerError));
      setNotice(json.notice ?? null);
      // The server caches the feeds, so show when the data was fetched, not now.
      setFetchedAt(json.fetchedAt ? new Date(json.fetchedAt) : null);
      setNow(Date.now());
    } catch (e: any) {
      if (seq === loadSeqRef.current) setErrors([{ kind: "load", message: String(e.message ?? e) }]);
    } finally {
      if (seq === loadSeqRef.current) setLoadingData(false);
    }
  }

  /** Bring the made-up fire's zones into view. */
  function fitToFire(zones: FC) {
    const L = LRef.current;
    const map = mapRef.current;
    if (!L || !map || !zones.features?.length) return;
    const bounds = L.geoJSON(zones).getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 13 });
  }

  /** Switch between the live layers, the simulated fire and the replay. */
  function switchView(next: LayerView) {
    if (next === viewRef.current) return;
    viewRef.current = next;
    setView(next);
    // A route checked against the other view no longer applies.
    setRoute(null);
    routeLayerRef.current?.clearLayers();
    fitNextRef.current = next !== "live";
    // The replay starts from the report of the fire and plays.
    stepRef.current = 0;
    setReplayAt({ step: 0, progress: 0 });
    setReplayPlaying(next === "replay");
    void loadData();
  }

  // ---- the replay's clock ----
  const replaySteps = view === "replay" ? (data?.replay?.steps.length ?? 0) : 0;
  useEffect(() => {
    if (!replayPlaying || !replaySteps) return;
    const id = setInterval(() => {
      setReplayAt((at) => {
        const next = advance(replaySteps, at.step, at.progress);
        return { step: next.step, progress: next.progress };
      });
    }, REPLAY_TICK_MS);
    return () => clearInterval(id);
  }, [replayPlaying, replaySteps]);

  // The last step stays on the map: the clock stops there.
  useEffect(() => {
    if (replayPlaying && replaySteps && replayAt.step >= replaySteps - 1) setReplayPlaying(false);
  }, [replayPlaying, replaySteps, replayAt.step]);

  // A new step: load its layers (and a route checked on the last one no longer applies).
  useEffect(() => {
    if (viewRef.current !== "replay" || replayAt.step === stepRef.current) return;
    stepRef.current = replayAt.step;
    setRoute(null);
    routeLayerRef.current?.clearLayers();
    void loadData();
    // loadData reads the refs; it is the same function for the map's life.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [replayAt.step]);

  function toggleReplay() {
    if (!replayPlaying && replaySteps && replayAt.step >= replaySteps - 1) {
      restartReplay();
      return;
    }
    setReplayPlaying((p) => !p);
  }

  function restartReplay() {
    setReplayAt({ step: 0, progress: 0 });
    setReplayPlaying(true);
  }

  function skipReplay() {
    setReplayAt((at) => ({ step: Math.min(at.step + 1, Math.max(replaySteps - 1, 0)), progress: 0 }));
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
    // A guest has no places, so there is nothing to grade (and no session to ask with).
    if (!member) return;
    let alive = true;
    landmarkStatuses(view, stepRef.current)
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
  }, [member, landmarks, data, view]);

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

  // ---- credit the elevation data when it shaped the simulated fire, and NIFC
  // for the replay's perimeters ----
  const terrainCredit = data?.simulation?.terrain ? t("map.demo.terrainCredit") : null;
  const replayCredit = data?.replay ? t("map.demo.nifcCredit") : null;
  useEffect(() => {
    const control = mapRef.current?.attributionControl;
    const credits = [terrainCredit, replayCredit].filter((c): c is string => !!c).map(esc);
    if (!control || !credits.length) return;
    credits.forEach((c) => control.addAttribution(c));
    return () => {
      credits.forEach((c) => control.removeAttribution(c));
    };
  }, [terrainCredit, replayCredit]);

  // ---- the replay's header clock and the step's caption ----
  const replay = view === "replay" ? (data?.replay ?? null) : null;
  const replayTime = replay
    ? format.dateTime(new Date(replayClock(replay.steps, replayAt.step, replayAt.progress)), {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZone: REPLAY_TIME_ZONE,
      })
    : "";
  const shown = replay?.steps[replay.step];
  const replayCaption = !shown
    ? null
    : shown.kind === "mapped"
      ? t("map.demo.replayStep.mapped", { acres: shown.acres ?? 0 })
      : t(`map.demo.replayStep.${shown.kind}`);

  // ---- draw fire + evac overlays ----
  useEffect(() => {
    const L = LRef.current;
    const map = mapRef.current;
    if (!L || !map || !data) return;

    const fire = fireLayerRef.current;
    fire.clearLayers();
    // The Simulate view without a home of theirs: mark the public place the
    // made-up fire is placed around.
    const sim = data.simulation;
    if (sim?.place) {
      const [lng, lat] = sim.anchor;
      L.marker([lat, lng], {
        title: t("map.demo.placeTitle", { place: sim.place }),
        alt: sim.place,
        icon: L.divIcon({
          className: "",
          iconSize: [28, 28],
          iconAnchor: [14, 14],
          html: `<div style="background:#374151;width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-size:14px;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.45)">📍</div>`,
        }),
      })
        .bindPopup(`<b>${esc(sim.place)}</b><br>${esc(t("map.demo.placePopup"))}`)
        .addTo(fire);
    }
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
            `<b>${esc(f.properties?.__name ?? t("map.evacArea"))}</b><br>${esc(t(`status.${status}.label`))}`
          );
        },
      }).addTo(evac);
    }
    // The layer styles are props that don't change while the map is open.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, overlays, t]);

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
        title: t("map.marker.title", {
          name: lm.name,
          status: st ? t(`status.${st}.label`) : t("map.marker.checking"),
        }),
        alt: lm.name,
        icon: L.divIcon({
          className: "",
          iconSize: [28, 28],
          iconAnchor: [14, 14],
          html: `<div style="background:${color};width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-size:14px;border:2px solid #fff;box-shadow:${shadow}">${KIND_GLYPH[lm.kind]}</div>`,
        }),
      })
        .bindPopup(
          `<b>${esc(lm.name)}</b>${lm.shared ? esc(t("map.marker.shared")) : ""}<br>${esc(
            st ? t(`status.${st}.label`) : t("map.places.checking")
          )}${statuses[lm.id]?.zoneName ? `<br>${esc(statuses[lm.id]?.zoneName)}` : ""}`
        )
        .addTo(place);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [landmarks, statuses, graded, gradeFailed, t]);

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
        lyr.bindPopup(
          `<b>${esc(p.event ?? t("map.alertFallback"))}</b><br>${esc(p.headline ?? p.areaDesc ?? "")}`
        );
      },
    }).addTo(layer);
  }, [alertGeo, overlays.alerts, t]);

  // ---- actions ----
  async function runGeocode(e: FormEvent) {
    e.preventDefault();
    if (geoQuery.trim().length < 3) return;
    setGeoBusy(true);
    setGeoResults([]);
    try {
      setGeoResults(await geocode(geoQuery.trim()));
    } catch (e: any) {
      setErrors([{ kind: "lookup", message: String(e.message ?? e) }]);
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
      setErrors([{ kind: "add", message: String(e.message ?? e) }]);
    }
  }

  async function removeLandmark(id: string) {
    try {
      await deleteLandmark(id);
      setLandmarks((xs) => xs.filter((x) => x.id !== id));
    } catch (e: any) {
      setErrors([{ kind: "delete", message: String(e.message ?? e) }]);
    }
  }

  async function runRoute() {
    if (!routeFrom || !routeTo || routeFrom === routeTo) return;
    setRouteBusy(true);
    setRoute(null);
    try {
      const r = await checkRouteDanger(routeFrom, routeTo, viewRef.current, stepRef.current);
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
      setErrors([{ kind: "route", message: String(e.message ?? e) }]);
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

  // NWS severities have `bugout.severity.<severity>`; a new one shows as sent.
  const severityLabel = (severity: string) =>
    SEVERITIES.has(severity) ? t(`severity.${severity}`) : severity;
  const layerName = (layer: string) =>
    LAYER_NAMES.has(layer) ? t(`map.layers.name.${layer}`) : layer;
  const errorText = (e: ErrorLine) =>
    e.kind === "layer"
      ? t("map.error.layer", { layer: layerName(e.layer), detail: e.detail })
      : t(`map.error.${e.kind}`, { message: e.message });
  // Names in a list, the screen language's way ("a, b").
  const listOf = (items: string[]) => format.list(items, { type: "unit", style: "short" });
  // When the map data was fetched, in the viewer's own zone, and how long ago.
  const ageText = (at: Date) =>
    t("map.footer.age", {
      time: format.dateTime(at, {
        hour: "numeric",
        minute: "2-digit",
        timeZone: browserTimeZone(),
      }),
      ago: t("map.footer.ago", {
        minutes: Math.max(0, Math.round((now - at.getTime()) / 60_000)),
      }),
    });

  return (
    <>
      <div
        id="ft-map"
        className={"absolute inset-0" + (demoStrip ? " ft-demo-strip" : "")}
        role="region"
        aria-label={t("map.regionLabel")}
      />

      {/* HOME risk banner — the at-a-glance answer */}
      {!member ? (
        <div className={"absolute inset-x-0 z-[1300] flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-brand-700 px-3 py-2 text-center text-sm text-white " + (demoStrip ? "top-8" : "top-0")}>
          <span>{t("map.guest.banner")}</span>
          <Link
            href="/login"
            className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 hover:bg-gray-100"
          >
            {t("map.guest.bannerAction")}
          </Link>
        </div>
      ) : home.has ? (
        <div
          role="status"
          aria-live="polite"
          className={"absolute inset-x-0 z-[1300] flex flex-wrap items-center justify-center gap-x-2 px-3 py-2 text-center shadow-md " + (demoStrip ? "top-8" : "top-0")}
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
            {t(`map.home.${home.status ?? "checking"}`)}
          </span>
          {home.status === "unknown" ? (
            <span className="text-xs">{t("map.home.unknownHint")}</span>
          ) : null}
          {home.zone && home.status !== "none" ? (
            <span className="text-xs opacity-90">{t("map.home.zone", { zone: home.zone })}</span>
          ) : null}
        </div>
      ) : (
        <div className={"absolute inset-x-0 z-[1300] flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-brand-700 px-3 py-2 text-center text-sm text-white " + (demoStrip ? "top-8" : "top-0")}>
          <span>{t.rich("map.welcome", { b: (chunks) => <b>{chunks}</b> })}</span>
          <button
            onClick={startSetHome}
            className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 hover:bg-gray-100"
          >
            {t("map.setHome")}
          </button>
        </div>
      )}

      {/* Demo sites: a thin neutral strip above the alert banner says what the
          map shows, with the switch between live data and the made-up fire. */}
      {demoStrip ? (
        <div
          role="note"
          className="absolute inset-x-0 top-0 z-[1350] flex h-8 items-center gap-2 bg-gray-900 px-3 text-xs text-white"
        >
          {replay ? (
            <>
              <span className="min-w-0 flex-1 truncate" title={notice ?? t("map.demo.replayed")}>
                {notice ?? t("map.demo.replayed")}
                {replayCaption ? <span className="hidden sm:inline"> · {replayCaption}</span> : null}
              </span>
              <span
                aria-label={t("map.demo.replayClock", { time: replayTime })}
                className="shrink-0 font-mono tabular-nums"
              >
                {replayTime}
              </span>
              <button
                type="button"
                aria-label={replayPlaying ? t("map.demo.pause") : t("map.demo.play")}
                title={replayPlaying ? t("map.demo.pause") : t("map.demo.play")}
                onClick={toggleReplay}
                className={REPLAY_BUTTON}
              >
                {replayPlaying ? "❚❚" : "▶"}
              </button>
              <button
                type="button"
                aria-label={t("map.demo.restart")}
                title={t("map.demo.restart")}
                onClick={restartReplay}
                className={REPLAY_BUTTON}
              >
                ⟲
              </button>
              <button
                type="button"
                aria-label={t("map.demo.skip")}
                title={t("map.demo.skip")}
                onClick={skipReplay}
                disabled={replayAt.step >= replay.steps.length - 1}
                className={REPLAY_BUTTON + " disabled:opacity-40"}
              >
                ⏭
              </button>
              <button type="button" aria-pressed onClick={() => switchView("live")} className={STRIP_BUTTON}>
                {t("map.demo.backToLive")}
              </button>
            </>
          ) : (
            <>
              <span className="min-w-0 flex-1 truncate">
                {[
                  view === "simulated" ? (notice ?? t("map.demo.simulated")) : t("map.demo.live"),
                  demoReset,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              {canSimulate && view === "simulated" ? (
                <button type="button" aria-pressed onClick={() => switchView("live")} className={STRIP_BUTTON}>
                  {t("map.demo.backToLive")}
                </button>
              ) : null}
              {canSimulate && view === "live" ? (
                <>
                  <button
                    type="button"
                    aria-pressed={false}
                    onClick={() => switchView("simulated")}
                    className={STRIP_BUTTON}
                  >
                    {t("map.demo.simulate")}
                  </button>
                  <button
                    type="button"
                    aria-pressed={false}
                    onClick={() => switchView("replay")}
                    className={STRIP_BUTTON}
                  >
                    {t("map.demo.replay")}
                  </button>
                </>
              ) : null}
            </>
          )}
        </div>
      ) : null}

      {placing ? (
        <div className={"absolute left-1/2 z-[1200] -translate-x-1/2 rounded-full bg-brand-600 px-4 py-1.5 text-sm text-white shadow " + (demoStrip ? "top-24" : "top-16")}>
          {t("map.placing")}
        </div>
      ) : null}

      {panelOpen ? (
      <aside className={"absolute right-3 z-[1100] flex w-[340px] max-w-[calc(100vw-24px)] flex-col overflow-auto rounded-2xl bg-white/97 p-4 shadow-2xl " + (demoStrip ? "top-[88px] max-h-[calc(100vh-104px)]" : "top-14 max-h-[calc(100vh-72px)]")}>
        <button
          onClick={() => setPanelOpen(false)}
          aria-label={t("map.hidePanel")}
          className="absolute right-2 top-2 z-10 rounded-full px-2 py-0.5 text-gray-500 hover:bg-gray-100 hover:text-gray-700"
        >
          ✕
        </button>
        <header>
          <h1 className="text-lg font-bold text-brand-700">{t("app.name")}</h1>
          <div className="mb-1 mt-0.5 h-[3px] w-8 rounded-full bg-accent-400" />
          <p className="text-xs leading-snug text-gray-500">
            {t.rich("map.disclaimer", { b: (chunks) => <b>{chunks}</b> })}
          </p>
          <Link
            href="/prepare"
            className="mt-1 inline-block text-xs font-medium text-accent-600 hover:underline"
          >
            {t("map.prepareLink")}
          </Link>
        </header>

        {/* Active zone profile */}
        {activeZone ? (
        <section className="mt-3">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            {t("map.zoneTitle", { zone: activeZone.label, region: activeZone.region })}
          </h2>
          <div className="mt-2 flex flex-wrap gap-1">
            {activeZone.hazards.map((h) => (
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
        </section>
        ) : null}

        {/* Active alerts (NWS) */}
        <section className="mt-3">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            {t("map.alerts.title")}{" "}
            <span className="text-gray-500">{t("map.alerts.titleSource")}</span>
          </h2>
          {alerts.length === 0 ? (
            <p className="mt-1 text-xs text-gray-500">{t("map.alerts.empty")}</p>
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
                    <span className="text-xs text-gray-600">
                      {t("map.alerts.severity", { severity: severityLabel(a.severity) })}
                    </span>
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
            {t("map.alerts.source")}
          </a>
        </section>

        {/* Your places: a guest gets the sign-in prompt instead */}
        {!member ? (
          <section className="mt-3" aria-labelledby="guest-places-title">
            <h2
              id="guest-places-title"
              className="text-xs font-semibold uppercase tracking-wide text-gray-500"
            >
              {t("map.places.title")}
            </h2>
            <div className="mt-2 rounded-lg border border-brand-100 bg-brand-50 p-3">
              <p className="text-sm leading-snug text-gray-700">
                {viewer.account ? t("map.guest.notMember") : t("map.guest.placesIntro")}
              </p>
              {viewer.account ? null : (
                <Link
                  href="/login"
                  className="mt-2 inline-block rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
                >
                  {t("map.guest.signIn")}
                </Link>
              )}
            </div>
          </section>
        ) : (
        <section className="mt-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
              {t("map.places.title")}
            </h2>
            <button
              onClick={startPlacing}
              className="rounded-md bg-brand-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-brand-700"
            >
              {t("map.places.tapMap")}
            </button>
          </div>

          {/* Add by address */}
          <form onSubmit={runGeocode} className="mt-2 flex gap-1.5">
            <input
              ref={geoInputRef}
              value={geoQuery}
              onChange={(e) => setGeoQuery(e.target.value)}
              placeholder={t("map.places.lookupPlaceholder")}
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            />
            <button
              type="submit"
              disabled={geoBusy}
              className="rounded-md border border-gray-300 px-2.5 py-1.5 text-sm hover:bg-gray-50 disabled:opacity-50"
            >
              {geoBusy ? t("map.places.finding") : t("map.places.find")}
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
            <p className="mt-2 text-xs text-gray-500">{t("map.places.empty")}</p>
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
                          title={t("map.places.sharedTitle")}
                        >
                          ★
                        </span>
                      ) : null}
                    </span>
                    <span
                      className="flex-none text-xs"
                      style={{ color: st ? STATUS_INFO[st].ink : STATUS_INFO.none.ink }}
                    >
                      {st ? t(`status.${st}.short`) : t("map.places.checking")}
                    </span>
                    {canManage ? (
                      <button
                        onClick={() => removeLandmark(lm.id)}
                        className="flex-none rounded p-1 text-sm leading-none text-gray-500 hover:bg-gray-100 hover:text-red-600"
                        aria-label={t("map.places.delete", { name: lm.name })}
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
                {t("map.newPlace.point", {
                  lat: format.number(pending.lat, { minimumFractionDigits: 4, maximumFractionDigits: 4 }),
                  lng: format.number(pending.lng, { minimumFractionDigits: 4, maximumFractionDigits: 4 }),
                })}
              </div>
              <input
                autoFocus
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder={t("map.newPlace.namePlaceholder")}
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
                  <span className="text-amber-600">★</span> {t("map.newPlace.shared")}
                </label>
              ) : null}
              <div className="flex gap-2">
                <select
                  aria-label={t("map.newPlace.kindLabel")}
                  value={form.kind}
                  onChange={(e) =>
                    setForm({ ...form, kind: e.target.value as LandmarkKind })
                  }
                  className="flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
                >
                  {KINDS.map((k) => (
                    <option key={k} value={k}>
                      {t(`kind.${k}`)}
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  className="rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
                >
                  {t("map.newPlace.save")}
                </button>
                <button
                  type="button"
                  aria-label={t("common.cancel")}
                  onClick={() => setPending(null)}
                  className="rounded-md border border-gray-300 px-2 py-1.5 text-sm"
                >
                  ✕
                </button>
              </div>
            </form>
          ) : null}
        </section>
        )}

        {/* Overlays */}
        <section className="mt-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            {t("map.layers.title")}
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
            {t("map.layers.fire")}{" "}
            <span className="text-gray-500">{t("map.layers.fireSource")}</span>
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
            {t("map.layers.evac")}{" "}
            <span className="text-gray-500">{t("map.layers.evacSource")}</span>
          </label>
          <label className="mt-1 flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={overlays.alerts}
              onChange={(e) => setOverlays({ ...overlays, alerts: e.target.checked })}
            />
            <span className="inline-block h-3 w-3 rounded-sm border border-dashed border-[#d7263d] bg-[#d7263d]/20" />
            {t("map.layers.alerts")}{" "}
            <span className="text-gray-500">{t("map.layers.alertsNote")}</span>
          </label>
          {overlays.evac && evacCount === 0 ? (
            <p className="mt-1 text-xs text-gray-500">{t("map.layers.noEvac")}</p>
          ) : null}
        </section>

        {/* Route danger — only useful with 2+ places (a member's) */}
        {member && landmarks.length >= 2 ? (
        <section className="mt-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            {t("map.route.title")}
          </h2>
          <p className="mt-1 text-xs leading-snug text-gray-500">
            {t.rich("map.route.intro", { b: (chunks) => <b>{chunks}</b> })}
          </p>
          <div className="mt-2 flex items-center gap-2">
            <select
              aria-label={t("map.route.fromLabel")}
              value={routeFrom}
              onChange={(e) => setRouteFrom(e.target.value)}
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            >
              <option value="">{t("map.route.from")}</option>
              {landmarks.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
            <span className="text-gray-500">→</span>
            <select
              aria-label={t("map.route.toLabel")}
              value={routeTo}
              onChange={(e) => setRouteTo(e.target.value)}
              className="min-w-0 flex-1 rounded-md border border-gray-300 px-2 py-1.5 text-sm"
            >
              <option value="">{t("map.route.to")}</option>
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
            {routeBusy ? t("map.route.checking") : t("map.route.check")}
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
                {t(
                  `map.route.result.${
                    route.crossesFire ? "crossesFire" : route.worst === "none" ? "clear" : route.worst
                  }`
                )}
              </b>
              {route.missingLayers.length ? (
                <div className="mt-0.5 text-xs text-gray-700">
                  {t("map.route.missing", {
                    layers: listOf(route.missingLayers.map(layerName)),
                  })}
                </div>
              ) : null}
              <div className="mt-0.5 text-xs text-gray-600">
                {route.mode === "driving" ? t("map.route.driving") : t("map.route.straight")}
                {route.distanceMiles != null
                  ? t(route.mode === "driving" ? "map.route.distance" : "map.route.distanceDirect", {
                      distance: format.number(route.distanceMiles, {
                        minimumFractionDigits: 1,
                        maximumFractionDigits: 1,
                      }),
                    })
                  : ""}
                {route.durationMin != null
                  ? t("map.route.duration", { minutes: Math.round(route.durationMin) })
                  : ""}
              </div>
              {route.activeEvacZones.length ? (
                <div className="mt-0.5 text-xs text-gray-600">
                  {t("map.route.through", { zones: listOf(route.activeEvacZones) })}
                </div>
              ) : null}
            </div>
          ) : null}
        </section>
        ) : null}

        {/* Level guide (collapsible to reduce first-run clutter) */}
        <details className="mt-4">
          <summary className="cursor-pointer list-none text-xs font-semibold uppercase tracking-wide text-gray-500">
            {t("map.levels.title")}
          </summary>
          <div className="mt-2 space-y-1.5">
            {LEVEL_GUIDE.map((lv) => (
              <div
                key={lv}
                className="rounded-lg border-l-4 bg-gray-50 p-2"
                style={{ borderColor: STATUS_INFO[lv].color }}
              >
                <div className="flex items-baseline gap-2">
                  <span
                    className="rounded px-1.5 py-0.5 text-xs font-bold"
                    style={{
                      background: STATUS_INFO[lv].color,
                      color: STATUS_INFO[lv].textOn,
                    }}
                  >
                    {t(`level.${lv}.tag`)}
                  </span>
                  <span
                    className="text-sm font-bold"
                    style={{ color: STATUS_INFO[lv].ink }}
                  >
                    {t(`level.${lv}.headline`)}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-snug text-gray-600">{t(`level.${lv}.body`)}</p>
              </div>
            ))}
          </div>
          <p className="mt-1 text-xs text-gray-500">
            {t.rich("map.levels.adapted", {
              link: (chunks) => (
                <a
                  className="underline"
                  target="_blank"
                  rel="noopener"
                  href="https://www.spokanecounty.gov/DocumentCenter/View/27197/Evacuation-Levels-Guidelines"
                >
                  {chunks}
                </a>
              ),
            })}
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
              {t("map.footer.refresh")}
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
                ? t("map.footer.updating")
                : fetchedAt
                  ? ageText(fetchedAt) +
                    (now - fetchedAt.getTime() > STALE_AFTER_MS ? t("map.footer.stale") : "")
                  : ""}
            </span>
          </div>
          {errors.length ? (
            <p role="alert" className="mt-1 whitespace-pre-wrap text-xs text-red-700">
              {errors.map(errorText).join("\n")}
            </p>
          ) : null}
          <p className="mt-2 text-xs leading-snug text-gray-500">
            {t("map.footer.credits")}{" "}
            <a
              className="underline"
              target="_blank"
              rel="noopener"
              href="https://srec911.maps.arcgis.com/apps/instant/lookup/index.html?appid=337af083184c474d9d9181bb44f957b0"
            >
              {t("map.footer.officialMap")}
            </a>
          </p>
        </footer>
      </aside>
      ) : null}

      {!panelOpen ? (
        <button
          onClick={() => setPanelOpen(true)}
          className={"absolute right-3 z-[1100] rounded-full bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white shadow-lg hover:bg-brand-700 " + (demoStrip ? "top-[88px]" : "top-14")}
        >
          {t("map.details")}
        </button>
      ) : null}

      {/* Zone selector (bottom bar) */}
      <div className="absolute bottom-3 left-3 right-3 z-[1050] flex items-center gap-1.5 overflow-x-auto rounded-full bg-white/95 px-2 py-1.5 shadow-lg sm:right-[356px]">
        <span className="flex-none px-1 text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("map.zones")}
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
            {z.label} <span className="opacity-80">{z.region}</span>
          </button>
        ))}
      </div>
    </>
  );
}
