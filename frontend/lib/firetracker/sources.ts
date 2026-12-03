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
// Words: `bugout.status.<status>.label`, `.short` and `.meaning`.
export const STATUS_INFO: Record<ZoneStatus, { color: string; textOn: string; ink: string }> = {
  l1: { color: "#2e9e3f", textOn: "#ffffff", ink: "#1c7a2f" },
  l2: { color: "#efc400", textOn: "#3a2a00", ink: "#8a6a00" },
  l3: { color: "#d7263d", textOn: "#ffffff", ink: "#b91f33" },
  none: { color: "#9aa7b1", textOn: "#1f2937", ink: "#5b6b78" },
  unknown: { color: "#f59e0b", textOn: "#1f1300", ink: "#92400e" },
};

/**
 * Sidebar level guide, in order. Its words (`bugout.level.<status>.tag`,
 * `.headline`, `.body`) are punchier rewrites of Spokane County's OFFICIAL
 * Level 1/2/3 definitions (as shown on the SREC evacuation map).
 */
export const LEVEL_GUIDE: ("l1" | "l2" | "l3")[] = ["l1", "l2", "l3"];
