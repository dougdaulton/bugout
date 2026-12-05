import { api } from "./client";
import type { FC } from "@/lib/geojson";
import type { AlertSummary } from "@/lib/hazards/alerts";

export type MapData = {
  fetchedAt: string;
  evacZones: FC;
  firePerimeters: FC;
  fireLocations: FC;
  errors: string[];
  /** Set when the layers are not live data (the demo's simulated fire). */
  notice: string | null;
  /**
   * The Simulate view only: where the made-up fire was placed ([lng, lat]),
   * and the fixed public place's name when it isn't the visitor's own home.
   */
  simulation: { anchor: [number, number]; place: string | null; terrain?: boolean } | null;
};

/**
 * Which layers to read: the live feeds, or (demo sites only) the made-up fire
 * placed around the visitor's home. A site that doesn't simulate ignores it.
 */
export type LayerView = "live" | "simulated";

/** The query string that asks for `view`; empty for the live layers. */
export function viewQuery(view: LayerView): string {
  return view === "simulated" ? "?view=simulated" : "";
}

export function mapData(view: LayerView = "live"): Promise<MapData> {
  return api<MapData>(`/api/v1/map-data${viewQuery(view)}`);
}

export type AlertsResponse = { geojson: FC; alerts: AlertSummary[]; error?: string };

export function alertsAt(lat: number, lng: number): Promise<AlertsResponse> {
  return api<AlertsResponse>(`/api/v1/alerts?lat=${lat}&lng=${lng}`);
}
