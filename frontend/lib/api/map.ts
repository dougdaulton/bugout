import { parseZones, type Zone } from "@/lib/hazards/zones";
import type { MapLayers } from "@/lib/maps/layers";
import { serverApi } from "./server";

/** Server components only: the base map and the fire and evacuation layers. */
export function fetchMapLayers(): Promise<MapLayers> {
  return serverApi<MapLayers>("/api/v1/map-layers");
}

/** Server components only: the zones of concern, the one list the pickers use. */
export async function fetchZones(): Promise<Zone[]> {
  return parseZones(await serverApi<unknown>("/api/v1/zones"));
}
