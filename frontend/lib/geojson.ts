// Loose GeoJSON typing for drawing layers the Python API returns.
export type Feature = {
  type: "Feature";
  geometry: { type: string; coordinates: unknown } | null;
  properties: Record<string, unknown>;
};
export type FC = { type: "FeatureCollection"; features: Feature[] };
