/**
 * NWS / NOAA alert display helpers. The feed itself is fetched by the Python
 * backend (GET /api/v1/alerts).
 */

export type AlertSummary = {
  id: string;
  event: string;
  headline: string;
  severity: string; // Extreme | Severe | Moderate | Minor | Unknown
  urgency: string;
  areaDesc: string;
  expires: string | null;
  hasGeometry: boolean;
};

export const ALERT_SEVERITY: Record<string, { color: string; rank: number }> = {
  Extreme: { color: "#7e0023", rank: 4 },
  Severe: { color: "#d7263d", rank: 3 },
  Moderate: { color: "#e8821e", rank: 2 },
  Minor: { color: "#f2c744", rank: 1 },
  Unknown: { color: "#9aa7b1", rank: 0 },
};

export function severityColor(sev: string): string {
  return (ALERT_SEVERITY[sev] ?? ALERT_SEVERITY.Unknown).color;
}
