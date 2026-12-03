import type { HazardType, Source } from "./hazards";

// Reputable sources for the kit checklists, shown under the lists in the UI.
export const KIT_SOURCES: Source[] = [
  { label: "Ready.gov — Build A Kit (FEMA)", url: "https://www.ready.gov/kit" },
  { label: "American Red Cross — Survival Kit Supplies", url: "https://www.redcross.org/get-help/how-to-prepare-for-emergencies/survival-kit-supplies.html" },
  { label: "CDC — Emergency Preparedness & Response", url: "https://emergency.cdc.gov/preparedness/" },
];

export const SHELTER_SOURCES: Source[] = [
  { label: "Ready.gov — Shelter (FEMA)", url: "https://www.ready.gov/shelter" },
  { label: "Ready.gov — Power Outages (FEMA)", url: "https://www.ready.gov/power-outages" },
  { label: "CDC — Emergency Preparedness & Response", url: "https://emergency.cdc.gov/preparedness/" },
];

/**
 * Bug-out kits. A base 72-hour kit for every environment, plus hazard-specific
 * add-ons. Adapted from Ready.gov and American Red Cross emergency-kit guidance.
 * Treat as a starting checklist, not exhaustive — tailor to your household.
 */
export const BASE_KIT: { title: string; items: string[] } = {
  title: "Base kit — every household (72 hours)",
  items: [
    "Water — 1 gallon per person per day, 3-day supply",
    "Non-perishable food — 3-day supply + manual can opener",
    "Prescription meds (7 days) + basic first-aid kit",
    "Flashlight + extra batteries; hand-crank/NOAA weather radio",
    "Phone charger + backup battery / power bank",
    "Cash in small bills",
    "Copies of IDs, insurance, deeds, scripts — in a waterproof bag",
    "Whistle, multi-tool, duct tape, work gloves",
    "N95 masks, sanitizer, wet wipes, garbage bags",
    "Change of clothes + sturdy shoes; blanket / emergency bivvy",
    "Local paper maps + written contact list + family meet-up plan",
    "Pet food/water/leash; baby/elder supplies as needed",
  ],
};

/**
 * Shelter-in-place kit. For staying put through an event (winter storm, hazmat,
 * extended outage, tornado, civil disruption). Longer horizon than a go-bag —
 * plan for ~2 weeks because utilities and services may fail.
 */
export const SHELTER_KIT: { title: string; items: string[] } = {
  title: "Shelter-in-place kit — staying put (aim for 2 weeks)",
  items: [
    "Water — 1 gal/person/day, 2-week supply + a way to purify (filter, tablets, or unscented bleach)",
    "Food — 2-week no-cook/non-perishable supply + manual can opener",
    "Sanitation — bucket toilet + heavy-duty liners, kitty litter, TP, hygiene supplies (sewer/water may be down)",
    "Backup power — power banks/solar charger; generator + fuel run OUTSIDE only, with a CO detector",
    "Stay-warm gear (layers, blankets) AND stay-cool gear (battery fans, cooling towels) — HVAC may fail",
    "Light + info — flashlights/headlamps, batteries, NOAA weather radio, written contact list",
    "First-aid kit + 2-week meds; backup for medical devices (CPAP battery, insulin cooling, O2)",
    "Seal-a-room kit — plastic sheeting + duct tape pre-cut for one interior room; N95s (hazmat/smoke)",
    "Fire safety — extinguisher; smoke + CO alarms with fresh batteries",
    "Cash in small bills (cards/ATMs may be down)",
    "Off-grid cooking — camp stove/grill used OUTSIDE only + fuel; matches/lighter",
    "Comfort + pets — books/games, kids' items; 2-week pet food/water/litter",
  ],
};

/**
 * Services you should be prepared to go without during a shelter-in-place, with
 * how to prep for each. The "what fails and how to cope" list.
 */
export const SERVICES_AT_RISK: { service: string; prep: string }[] = [
  { service: "Electricity / grid power", prep: "Backup power + lights; keep fridge/freezer closed; know which meds need refrigeration; surge-protect electronics." },
  { service: "Running water", prep: "Store water ahead; fill tubs/containers before a known event; have a purification method." },
  { service: "Sewer / flushing toilets", prep: "Emergency toilet — bucket, liners, kitty litter; conserve and bag waste." },
  { service: "Heat / natural gas", prep: "Alternate heat source + fuel; layers and blankets; CO detector; keep faucets dripping to avoid frozen pipes." },
  { service: "Internet & cell service", prep: "Battery NOAA radio for news; written contacts + a family meet-up plan; offline maps; don't rely on apps." },
  { service: "Banking / ATMs / card payments", prep: "Keep cash in small bills on hand — payment systems need power and network." },
  { service: "Fuel / gas stations", prep: "Pumps need electricity — keep your tank at least half full going into a season/event." },
  { service: "Groceries, deliveries & supply chain", prep: "Stock 2 weeks of food, water, meds, and essentials before you need them." },
  { service: "Trash & mail pickup", prep: "Extra heavy-duty bags; plan to store and manage waste for a while." },
  { service: "Medical care / pharmacy / fast 911", prep: "Carry extra meds and basic first-aid skills; expect emergency services to be slower or overwhelmed." },
];

export const HAZARD_KITS: Record<HazardType, string[]> = {
  wildfire: [
    "N95/P100 respirators for smoke; goggles",
    "Cotton/wool clothing (avoid synthetics that melt)",
    "Go-bags staged by the door; car fueled, parked facing out",
    "Pre-planned evacuation routes (2+) and a rally point",
    "Defensible space cleared; gutters clear; hose accessible",
  ],
  hurricane: [
    "Plywood/shutters; sandbags; secure or bring in outdoor items",
    "Fill tubs/containers with water; fill the gas tank early",
    "Know your evacuation zone, route, and nearest shelter",
    "Waterproof document pouch; life jackets if flood-prone",
    "Tarp, rope, and basic roof-leak supplies for after",
  ],
  tornado: [
    "Identify the safe room: interior, lowest floor, no windows",
    "Helmets (bike/sports) + sturdy shoes by the safe room",
    "Weather radio with battery backup and alerts on",
    "Whistle to signal if trapped after the storm",
  ],
  winter_storm: [
    "Warm layers, hats, gloves, extra blankets / sleeping bags",
    "Alternate heat source + fuel (and CO detector!)",
    "Snow shovel, ice melt/sand; hand & foot warmers",
    "Winter car kit: blanket, food, sand, jumper cables, flares",
    "Keep faucets dripping to prevent frozen pipes",
  ],
  flood: [
    "Plan a route to higher ground; know it's never safe to drive through water",
    "Waterproof dry bags; elevate valuables and utilities",
    "Life jackets for non-swimmers / kids",
    "Rubber boots, gloves; bleach for post-flood cleanup",
  ],
  earthquake: [
    "Secure tall furniture, water heater, and heavy items to walls",
    "Sturdy shoes + flashlight stored by every bed",
    "Gas shut-off wrench at the meter; know how to use it",
    "Practice Drop, Cover, and Hold On; pick post-quake meet-up",
  ],
  tsunami: [
    "Know the inundation zone and the on-foot route to high ground",
    "After strong coastal shaking, move inland/uphill immediately — don't wait for an alert",
    "Grab-and-go bag light enough to move fast on foot",
  ],
  heat: [
    "Extra water + electrolyte packets; cooling towels",
    "Know the nearest cooling centers and their hours",
    "Battery fans; light, loose clothing; sunscreen",
    "Never leave kids/pets/elders in vehicles; check on neighbors",
  ],
  drought: [
    "Store extra water; plan for conservation/rationing",
    "Reduce yard fire fuel; follow burn bans",
    "Backup plan for well/water-supply interruptions",
  ],
};
