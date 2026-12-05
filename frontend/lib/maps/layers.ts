/**
 * Map layers as the backend registers them on Sane's maps plugin (served at
 * GET /api/v1/map-layers). Client-safe: no server imports.
 */

/** One map layer as the backend registered it on Sane's maps plugin. */
export type MapLayer = {
  id: string;
  name: string;
  description: string;
  kind: "fill" | "line" | "circle";
  style: {
    color: string;
    opacity: number;
    lineWidth: number;
    circleRadius: number;
    /** Colour features by this property's value (looked up in colorMap). */
    colorProperty: string | null;
    colorMap: Record<string, string>;
  };
  legend: { label: string; color: string; value: string | null }[];
  fetchedAt: string | null;
  error: string | null;
};

export type MapLayers = {
  tiles: { url: string; attribution: string };
  layers: MapLayer[];
  /** Demo sites only: offer the Simulate button (a made-up fire). */
  simulate?: boolean;
};

/** The ids of the layers the backend registers (backend/app/adapters/sane/maps.py). */
export const LAYER_ID = {
  evacZones: "evac-zones",
  firePerimeters: "fire-perimeters",
  fireLocations: "fire-locations",
} as const;

/** Drawing defaults for a layer the backend didn't list: one plain colour. */
export function fallbackLayer(id: string, kind: MapLayer["kind"], color: string): MapLayer {
  return {
    id,
    name: id,
    description: "",
    kind,
    style: {
      color,
      opacity: kind === "circle" ? 0.9 : 0.25,
      lineWidth: 2,
      circleRadius: 6,
      colorProperty: null,
      colorMap: {},
    },
    legend: [],
    fetchedAt: null,
    error: null,
  };
}

/** The layer with this id, or a plain fallback so the map still draws. */
export function findLayer(
  layers: MapLayer[],
  id: string,
  kind: MapLayer["kind"],
  color: string
): MapLayer {
  return layers.find((l) => l.id === id) ?? fallbackLayer(id, kind, color);
}
