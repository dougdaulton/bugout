import { api } from "./client";

export type LandmarkKind = "home" | "rally" | "person" | "place";

export type Landmark = {
  id: string;
  userId: string;
  name: string;
  kind: LandmarkKind;
  lat: number;
  lng: number;
  notes: string | null;
  shared: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
};

export type LandmarkInput = {
  name: string;
  kind: LandmarkKind;
  lat: number;
  lng: number;
  notes?: string | null;
  shared?: boolean;
};

export function listLandmarks(): Promise<Landmark[]> {
  return api<Landmark[]>("/api/v1/landmarks");
}

export function createLandmark(input: LandmarkInput): Promise<Landmark> {
  return api<Landmark>("/api/v1/landmarks", { method: "POST", body: input });
}

export function updateLandmark(
  id: string,
  input: Partial<LandmarkInput>
): Promise<Landmark> {
  return api<Landmark>(`/api/v1/landmarks/${id}`, { method: "PATCH", body: input });
}

export function deleteLandmark(id: string): Promise<void> {
  return api<void>(`/api/v1/landmarks/${id}`, { method: "DELETE" });
}

import type { ZoneStatus } from "@/lib/firetracker/sources";
export type { ZoneStatus };

export type LandmarkStatuses = {
  statuses: Record<string, { status: ZoneStatus; zoneName: string | null }>;
  home:
    | { has: false }
    | { has: true; status: ZoneStatus; zone: string | null; loaded: boolean };
};

/** Evacuation-zone status of every visible landmark, graded by the backend. */
export function landmarkStatuses(): Promise<LandmarkStatuses> {
  return api<LandmarkStatuses>("/api/v1/landmarks/status");
}

export type RouteDanger = {
  mode: "driving" | "straight-line";
  distanceMiles: number | null;
  durationMin: number | null;
  crossesFire: boolean;
  activeEvacZones: string[];
  worst: "none" | "l2" | "l3" | "unknown";
  /** Hazard layers that couldn't be read; any entry means the check is incomplete. */
  missingLayers: string[];
  coords: [number, number][];
};

export function checkRouteDanger(
  fromId: string,
  toId: string
): Promise<RouteDanger> {
  return api<RouteDanger>("/api/v1/route-danger", {
    method: "POST",
    body: { fromId, toId },
  });
}
