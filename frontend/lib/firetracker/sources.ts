/**
 * Display constants for the map screen. Feed URLs, the area of interest and the
 * zone-grading rules now live in the Python backend (backend/app/domain).
 */

export const MAP_DEFAULT = { lat: 47.7, lng: -117.3, zoom: 11 };

// Official Spokane color scheme: Level 1 = GREEN, 2 = YELLOW, 3 = RED.
// "unknown" = the evacuation feed couldn't be read. Never show it as "none":
// an outage is not an all-clear.
export type ZoneStatus = "l1" | "l2" | "l3" | "none" | "unknown";

// The map's zone fills come from the evac layer's style (GET /api/v1/map-layers,
// set in backend/app/domain/catalog.py); these colours are for the status chips
// and banner, and match it.
// `color` = fill. `textOn` = legible text color ON that fill. `ink` = a
// darkened version legible as text ON WHITE (yellow-on-white is illegible).
export const STATUS_INFO: Record<
  ZoneStatus,
  { color: string; textOn: string; ink: string; label: string; meaning: string }
> = {
  l1: { color: "#2e9e3f", textOn: "#ffffff", ink: "#1c7a2f", label: "Level 1 — Ready", meaning: "Be aware; prepare to leave. Evacuation is voluntary at this stage." },
  l2: { color: "#efc400", textOn: "#3a2a00", ink: "#8a6a00", label: "Level 2 — Set", meaning: "Significant danger. Be ready to leave at a moment's notice." },
  l3: { color: "#d7263d", textOn: "#ffffff", ink: "#b91f33", label: "Level 3 — Go", meaning: "Leave immediately. Danger is current or imminent." },
  none: { color: "#9aa7b1", textOn: "#1f2937", ink: "#5b6b78", label: "No active zone", meaning: "Not inside an active evacuation area right now." },
  unknown: { color: "#f59e0b", textOn: "#1f1300", ink: "#92400e", label: "Status unknown", meaning: "Evacuation data couldn't be loaded, so this place can't be checked. Check Alert Spokane." },
};

/**
 * Sidebar level guide — punchier rewrites of Spokane County's OFFICIAL Level
 * 1/2/3 definitions (as shown on the SREC evacuation map).
 */
export const LEVEL_GUIDE: {
  status: ZoneStatus;
  tag: string;
  headline: string;
  body: string;
}[] = [
  {
    status: "l1",
    tag: "Level 1",
    headline: "READY",
    body: "Danger exists in your area — stay tuned to local media. Evacuation is voluntary now, but get your go-bags, documents, meds and pets ready. Special-needs households: start arranging to leave.",
  },
  {
    status: "l2",
    tag: "Level 2",
    headline: "SET",
    body: "Significant danger. Voluntarily relocate to a shelter or outside the area now — or, if you stay, be ready to go at a moment's notice. Crews may not be able to warn you if conditions turn fast.",
  },
  {
    status: "l3",
    tag: "Level 3",
    headline: "GO NOW",
    body: "Danger is current or imminent — leave immediately. Don't stop to gather things. Watch for emergency crews directing the evacuation. If separated, meet at your rally point and do not go back.",
  },
];
