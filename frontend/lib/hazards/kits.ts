import type { HazardType, Source } from "./hazards";

/*
 * The checklists. Each item is an id; its words are in messages/<language>.json
 * under `bugout.kit.base.items.<id>`, `bugout.kit.shelter.items.<id>`,
 * `bugout.kit.hazard.<hazard>.<id>` and `bugout.service.<id>`.
 */

// Reputable sources for the kit checklists, shown under the lists in the UI.
export const KIT_SOURCES: Source[] = [
  { key: "source.readyKit", url: "https://www.ready.gov/kit" },
  { key: "source.redCross", url: "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/survival-kit-supplies.html" },
  { key: "source.cdc", url: "https://emergency.cdc.gov/preparedness/" },
];

export const SHELTER_SOURCES: Source[] = [
  { key: "source.readyShelter", url: "https://www.ready.gov/shelter" },
  { key: "source.readyPower", url: "https://www.ready.gov/power-outages" },
  { key: "source.cdc", url: "https://emergency.cdc.gov/preparedness/" },
];

/**
 * Bug-out kits. A base 72-hour kit for every environment, plus hazard-specific
 * add-ons. Adapted from Ready.gov and American Red Cross emergency-kit guidance.
 * Treat as a starting checklist, not exhaustive — tailor to your household.
 */
export const BASE_KIT: string[] = [
  "water",
  "food",
  "meds",
  "light",
  "power",
  "cash",
  "documents",
  "tools",
  "hygiene",
  "clothing",
  "plans",
  "dependents",
];

/**
 * Shelter-in-place kit. For staying put through an event (winter storm, hazmat,
 * extended outage, tornado, civil disruption). Longer horizon than a go-bag —
 * plan for ~2 weeks because utilities and services may fail.
 */
export const SHELTER_KIT: string[] = [
  "water",
  "food",
  "sanitation",
  "power",
  "climate",
  "info",
  "medical",
  "sealRoom",
  "fireSafety",
  "cash",
  "cooking",
  "comfort",
];

/**
 * Services you should be prepared to go without during a shelter-in-place, with
 * how to prep for each (`bugout.service.<id>.name` and `.prep`).
 */
export const SERVICES_AT_RISK: string[] = [
  "power",
  "water",
  "sewer",
  "heat",
  "comms",
  "banking",
  "fuel",
  "supply",
  "trash",
  "medical",
];

export const HAZARD_KITS: Record<HazardType, string[]> = {
  wildfire: ["respirators", "clothing", "staged", "routes", "defensible"],
  hurricane: ["shutters", "fill", "zone", "waterproof", "repairs"],
  tornado: ["safeRoom", "helmets", "radio", "whistle"],
  winter_storm: ["layers", "heat", "snow", "car", "pipes"],
  flood: ["route", "dryBags", "lifeJackets", "cleanup"],
  earthquake: ["secure", "bedside", "gas", "drill"],
  tsunami: ["zone", "move", "bag"],
  heat: ["water", "cooling", "gear", "vehicles"],
  drought: ["water", "fuel", "supply"],
};
