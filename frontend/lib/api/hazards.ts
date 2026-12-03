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
};

export function mapData(): Promise<MapData> {
  return api<MapData>("/api/v1/map-data");
}

export type AlertsResponse = { geojson: FC; alerts: AlertSummary[]; error?: string };

export function alertsAt(lat: number, lng: number): Promise<AlertsResponse> {
  return api<AlertsResponse>(`/api/v1/alerts?lat=${lat}&lng=${lng}`);
}
