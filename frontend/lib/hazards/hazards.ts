/**
 * Hazard catalog. The set of natural-disaster types Bugout understands, with
 * the display metadata that drives per-zone profiles and kit selection.
 *
 * Data sources (wired in P2): NWS api.weather.gov active alerts cover hurricane,
 * tornado, winter_storm, flood, heat, tsunami; USGS covers earthquake; NIFC
 * covers wildfire. (Listed here for reference; this file is display-only.)
 */
export type HazardType =
  | "wildfire"
  | "hurricane"
  | "tornado"
  | "winter_storm"
  | "flood"
  | "earthquake"
  | "tsunami"
  | "heat"
  | "drought";

export type Source = { label: string; url: string };

// Authoritative reference per hazard (FEMA/Ready.gov; live-data agency noted in
// the module comment). Shown as "Sources" under each list in the UI.
export const HAZARD_SOURCES: Record<HazardType, Source> = {
  wildfire: { label: "Ready.gov — Wildfires (FEMA)", url: "https://www.ready.gov/wildfires" },
  hurricane: { label: "Ready.gov — Hurricanes (FEMA)", url: "https://www.ready.gov/hurricanes" },
  tornado: { label: "Ready.gov — Tornadoes (FEMA)", url: "https://www.ready.gov/tornadoes" },
  winter_storm: { label: "Ready.gov — Winter Weather (FEMA)", url: "https://www.ready.gov/winter-weather" },
  flood: { label: "Ready.gov — Floods (FEMA)", url: "https://www.ready.gov/floods" },
  earthquake: { label: "Ready.gov — Earthquakes (FEMA)", url: "https://www.ready.gov/earthquakes" },
  tsunami: { label: "Ready.gov — Tsunamis (FEMA)", url: "https://www.ready.gov/tsunamis" },
  heat: { label: "Ready.gov — Extreme Heat (FEMA)", url: "https://www.ready.gov/heat" },
  drought: { label: "Ready.gov — Drought (FEMA)", url: "https://www.ready.gov/droughts" },
};

// Typical first response per hazard. "either" depends on the specific event/zone
// (e.g. hurricane: shelter inland, evacuate surge/evac zones).
export type HazardAction = "shelter" | "evacuate" | "either";

// Plain-English guidance for the "either" (Depends) cases.
export const HAZARD_GUIDANCE: Partial<Record<HazardType, string>> = {
  hurricane:
    "Stay or go depends on your exact spot: evacuate if you're in a storm-surge / evacuation zone, on a barrier island, or in a mobile/manufactured home. Otherwise shelter inland in a sturdy, well-built structure. Learn your local evacuation zone before hurricane season.",
};

export const ACTION_BY_HAZARD: Record<HazardType, HazardAction> = {
  wildfire: "evacuate",
  hurricane: "either",
  tornado: "shelter",
  winter_storm: "shelter",
  flood: "evacuate",
  earthquake: "shelter",
  tsunami: "evacuate",
  heat: "shelter",
  drought: "shelter",
};

export const HAZARDS: Record<
  HazardType,
  { label: string; icon: string; color: string; blurb: string }
> = {
  wildfire: { label: "Wildfire", icon: "🔥", color: "#d7263d", blurb: "Fast-moving fire + smoke; evacuation can come with little notice." },
  hurricane: { label: "Hurricane", icon: "🌀", color: "#1f6f8b", blurb: "High wind, storm surge, and flooding; days of warning, then go." },
  tornado: { label: "Tornado", icon: "🌪️", color: "#5b5bd6", blurb: "Violent wind with minutes of warning; shelter low and interior." },
  winter_storm: { label: "Winter storm", icon: "❄️", color: "#297ab1", blurb: "Snow, ice, bomb cyclones, power loss, dangerous cold." },
  flood: { label: "Flood", icon: "🌊", color: "#238277", blurb: "Rising or flash water; never drive through it; get to high ground." },
  earthquake: { label: "Earthquake", icon: "🟤", color: "#8a5a2b", blurb: "No warning; drop, cover, hold; aftershocks follow." },
  tsunami: { label: "Tsunami", icon: "🌊", color: "#1d4e89", blurb: "After a coastal quake, get to high ground on foot immediately." },
  heat: { label: "Extreme heat", icon: "🥵", color: "#ae6116", blurb: "Prolonged dangerous heat; hydration and cooling are survival gear." },
  drought: { label: "Drought", icon: "🏜️", color: "#8d6e53", blurb: "Water scarcity and elevated fire risk over a long period." },
};
