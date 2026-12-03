import { api } from "./client";

export type GeoCandidate = { label: string; lat: number; lng: number };

export function geocode(q: string): Promise<GeoCandidate[]> {
  return api<GeoCandidate[]>(`/api/v1/geocode?q=${encodeURIComponent(q)}`);
}
