import { HAZARDS, type HazardType } from "./hazards";

/**
 * Zones of Concern: admin-curated, listed once in the backend
 * (backend/app/domain/catalog.py) and read from GET /api/v1/zones.
 */
export type Zone = {
  id: string;
  label: string;
  region: string;
  lat: number;
  lng: number;
  zoom: number;
  hazards: HazardType[]; // ordered by relevance
};

function isHazard(h: unknown): h is HazardType {
  return typeof h === "string" && Object.prototype.hasOwnProperty.call(HAZARDS, h);
}

/**
 * The API's zones, keeping only well-formed ones. A hazard these screens have
 * no text or kit for is dropped rather than drawn as a blank badge.
 */
export function parseZones(raw: unknown): Zone[] {
  if (!Array.isArray(raw)) return [];
  const out: Zone[] = [];
  for (const z of raw) {
    if (!z || typeof z !== "object") continue;
    const { id, label, region, lat, lng, zoom, hazards } = z as Record<string, unknown>;
    if (
      typeof id !== "string" ||
      typeof label !== "string" ||
      typeof lat !== "number" ||
      typeof lng !== "number"
    ) {
      continue;
    }
    out.push({
      id,
      label,
      region: typeof region === "string" ? region : "",
      lat,
      lng,
      zoom: typeof zoom === "number" ? zoom : 11,
      hazards: Array.isArray(hazards) ? hazards.filter(isHazard) : [],
    });
  }
  return out;
}
