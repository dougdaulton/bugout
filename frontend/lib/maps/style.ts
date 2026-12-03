import type { MapLayer } from "./layers";

/**
 * Pure style helpers: a layer's style hints (from Sane's maps plugin, via the
 * backend) to Leaflet path and marker options: the Leaflet counterpart of the
 * plugin's MapLibre helpers, until those ship in a package the screens can use.
 */

/** A feature's colour: by property when the layer maps one, else the layer colour. */
export function featureColor(
  layer: Pick<MapLayer, "style">,
  properties: Record<string, unknown> | null | undefined
): string {
  const { colorProperty, colorMap, color } = layer.style;
  if (colorProperty && properties) {
    const value = properties[colorProperty];
    if (value !== null && value !== undefined) {
      const mapped = colorMap[String(value)];
      if (mapped) return mapped;
    }
  }
  return color;
}

/** Leaflet options for a polygon or line feature. */
export function pathOptions(
  layer: Pick<MapLayer, "style" | "kind">,
  properties: Record<string, unknown> | null | undefined
) {
  const c = featureColor(layer, properties);
  return {
    color: c,
    weight: layer.style.lineWidth,
    fillColor: c,
    fillOpacity: layer.kind === "line" ? 0 : layer.style.opacity,
  };
}

/** Leaflet circle-marker options for a point feature. */
export function circleOptions(
  layer: Pick<MapLayer, "style">,
  properties: Record<string, unknown> | null | undefined
) {
  const c = featureColor(layer, properties);
  return {
    radius: layer.style.circleRadius,
    color: c,
    weight: 1,
    fillColor: c,
    fillOpacity: layer.style.opacity,
  };
}
