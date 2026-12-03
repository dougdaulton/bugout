import { describe, expect, it } from "vitest";
import { parseZones } from "../lib/hazards/zones";
import { LAYER_ID, findLayer, type MapLayer } from "../lib/maps/layers";
import { circleOptions, featureColor, pathOptions } from "../lib/maps/style";

// The evacuation layer as GET /api/v1/map-layers describes it.
const evac: MapLayer = {
  id: "evac-zones",
  name: "Evacuation zones",
  description: "",
  kind: "fill",
  style: {
    color: "#9aa7b1",
    opacity: 0.22,
    lineWidth: 2,
    circleRadius: 6,
    colorProperty: "__level",
    colorMap: { "1": "#2e9e3f", "2": "#efc400", "3": "#d7263d" },
  },
  legend: [],
  fetchedAt: null,
  error: null,
};

describe("layer styles from the maps plugin", () => {
  it("colours evacuation zones by level, grey when a zone has none", () => {
    expect(featureColor(evac, { __level: 3 })).toBe("#d7263d");
    expect(featureColor(evac, { __level: 1 })).toBe("#2e9e3f");
    expect(featureColor(evac, { __level: null })).toBe("#9aa7b1");
    expect(featureColor(evac, {})).toBe("#9aa7b1");
    expect(featureColor(evac, null)).toBe("#9aa7b1");
  });

  it("turns style hints into Leaflet options", () => {
    expect(pathOptions(evac, { __level: 2 })).toEqual({
      color: "#efc400",
      weight: 2,
      fillColor: "#efc400",
      fillOpacity: 0.22,
    });
    const point = { ...evac, kind: "circle" as const, style: { ...evac.style, colorProperty: null, opacity: 0.9 } };
    expect(circleOptions(point, {})).toMatchObject({ radius: 6, fillColor: "#9aa7b1", fillOpacity: 0.9 });
  });

  it("still draws a layer the backend didn't list", () => {
    const layer = findLayer([evac], LAYER_ID.firePerimeters, "fill", "#b23b3b");
    expect(layer.id).toBe("fire-perimeters");
    expect(featureColor(layer, { __level: 3 })).toBe("#b23b3b");
    expect(findLayer([evac], LAYER_ID.evacZones, "fill", "#000")).toBe(evac);
  });
});

describe("zones of concern from the API", () => {
  it("keeps well-formed zones and drops hazards the screens don't know", () => {
    const zones = parseZones([
      { id: "spokane", label: "Spokane", region: "WA", lat: 47.66, lng: -117.43, zoom: 11, hazards: ["wildfire", "meteor"] },
      { id: "broken", label: "No position" },
      "nonsense",
    ]);
    expect(zones).toEqual([
      { id: "spokane", label: "Spokane", region: "WA", lat: 47.66, lng: -117.43, zoom: 11, hazards: ["wildfire"] },
    ]);
    expect(parseZones({ not: "a list" })).toEqual([]);
  });
});
