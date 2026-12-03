import type { HazardType } from "./hazards";

/**
 * Zones of Concern — admin-curated for now (static). Later these become DB
 * rows (admin-shared + user-personal, per the roadmap) with home-base + address.
 */
export type Zone = {
  id: string;
  label: string;
  region: string;
  lat: number;
  lng: number;
  zoom: number;
  hazards: HazardType[]; // ordered by relevance
};

export const ZONES: Zone[] = [
  { id: "spokane", label: "Spokane", region: "WA", lat: 47.66, lng: -117.43, zoom: 11, hazards: ["wildfire"] },
  { id: "san_juan", label: "San Juan", region: "PR", lat: 18.47, lng: -66.11, zoom: 11, hazards: ["hurricane", "flood", "earthquake"] },
  { id: "coastal_carolina", label: "Coastal Carolina", region: "NC", lat: 34.22, lng: -77.94, zoom: 10, hazards: ["hurricane", "flood", "tornado"] },
  { id: "nyc", label: "New York City", region: "NY", lat: 40.71, lng: -74.01, zoom: 11, hazards: ["winter_storm", "flood", "hurricane", "heat"] },
  { id: "cincinnati", label: "Cincinnati", region: "OH", lat: 39.10, lng: -84.51, zoom: 11, hazards: ["tornado", "winter_storm", "flood"] },
  { id: "seattle", label: "Seattle", region: "WA", lat: 47.61, lng: -122.33, zoom: 11, hazards: ["earthquake", "tsunami", "winter_storm", "wildfire"] },
  { id: "las_vegas", label: "Las Vegas", region: "NV", lat: 36.17, lng: -115.14, zoom: 11, hazards: ["heat", "flood", "earthquake"] },
  { id: "santa_fe", label: "Santa Fe", region: "NM", lat: 35.69, lng: -105.94, zoom: 11, hazards: ["wildfire", "winter_storm", "flood"] },
  { id: "waukesha", label: "Waukesha", region: "WI", lat: 43.01, lng: -88.23, zoom: 11, hazards: ["tornado", "winter_storm", "flood"] },
  { id: "pueblo", label: "Pueblo", region: "CO", lat: 38.25, lng: -104.61, zoom: 11, hazards: ["wildfire", "tornado", "winter_storm", "flood", "heat"] },
  { id: "miami", label: "Miami", region: "FL", lat: 25.76, lng: -80.19, zoom: 11, hazards: ["hurricane", "flood", "tornado", "heat"] },
  { id: "naples", label: "Naples", region: "FL", lat: 26.14, lng: -81.79, zoom: 11, hazards: ["hurricane", "flood", "heat"] },
];
