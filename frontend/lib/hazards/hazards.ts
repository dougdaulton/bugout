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

/** A reference link. Its label is the string `bugout.<key>` in messages/<language>.json. */
export type Source = { key: string; url: string };

// Authoritative reference per hazard (FEMA/Ready.gov; live-data agency noted in
// the module comment). Shown as "Sources" under each list in the UI.
export const HAZARD_SOURCES: Record<HazardType, Source> = {
  wildfire: { key: "source.hazard.wildfire", url: "https://www.ready.gov/wildfires" },
  hurricane: { key: "source.hazard.hurricane", url: "https://www.ready.gov/hurricanes" },
  tornado: { key: "source.hazard.tornado", url: "https://www.ready.gov/tornadoes" },
  winter_storm: { key: "source.hazard.winter_storm", url: "https://www.ready.gov/winter-weather" },
  flood: { key: "source.hazard.flood", url: "https://www.ready.gov/floods" },
  earthquake: { key: "source.hazard.earthquake", url: "https://www.ready.gov/earthquakes" },
  tsunami: { key: "source.hazard.tsunami", url: "https://www.ready.gov/tsunamis" },
  heat: { key: "source.hazard.heat", url: "https://www.ready.gov/heat" },
  drought: { key: "source.hazard.drought", url: "https://www.ready.gov/droughts" },
};

// Typical first response per hazard. "either" depends on the specific event/zone
// (e.g. hurricane: shelter inland, evacuate surge/evac zones). Its badge text is
// `bugout.action.<action>`.
export type HazardAction = "shelter" | "evacuate" | "either";

// Hazards with plain-English guidance for the "either" (Depends) case, in
// `bugout.hazard.<hazard>.guidance`.
export const HAZARDS_WITH_GUIDANCE: ReadonlySet<HazardType> = new Set<HazardType>(["hurricane"]);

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

// Icon and color per hazard. Its name and blurb are `bugout.hazard.<hazard>.label`
// and `.blurb`.
export const HAZARDS: Record<HazardType, { icon: string; color: string }> = {
  wildfire: { icon: "🔥", color: "#d7263d" },
  hurricane: { icon: "🌀", color: "#1f6f8b" },
  tornado: { icon: "🌪️", color: "#5b5bd6" },
  winter_storm: { icon: "❄️", color: "#2b7fb8" },
  flood: { icon: "🌊", color: "#2a9d8f" },
  earthquake: { icon: "🟤", color: "#8a5a2b" },
  tsunami: { icon: "🌊", color: "#1d4e89" },
  heat: { icon: "🥵", color: "#e8821e" },
  drought: { icon: "🏜️", color: "#b08968" },
};
