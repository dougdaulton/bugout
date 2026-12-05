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
  /** The Replay view only: this step, the whole timeline, and NIFC's incident id. */
  replay: Replay | null;
};

export type ReplayStep = {
  /** The time the step shows, with its offset (Pacific time). */
  at: string;
  kind: "reported" | "mapped" | "contained";
  acres: number | null;
};

export type Replay = { step: number; steps: ReplayStep[]; incident: string };

/**
 * Which layers to read: the live feeds, or (demo sites only) the made-up fire
 * placed around the visitor's home, or a step of the August 2026 replay. A
 * site that doesn't simulate ignores it.
 */
export type LayerView = "live" | "simulated" | "replay";

/** The query string that asks for `view` (and the replay's `step`); empty for the live layers. */
export function viewQuery(view: LayerView, step = 0): string {
  if (view === "simulated") return "?view=simulated";
  if (view === "replay") return `?view=replay&step=${Math.max(0, Math.trunc(step))}`;
  return "";
}

export function mapData(view: LayerView = "live", step = 0): Promise<MapData> {
  return api<MapData>(`/api/v1/map-data${viewQuery(view, step)}`);
}

export type AlertsResponse = { geojson: FC; alerts: AlertSummary[]; error?: string };

export function alertsAt(lat: number, lng: number): Promise<AlertsResponse> {
  return api<AlertsResponse>(`/api/v1/alerts?lat=${lat}&lng=${lng}`);
}
