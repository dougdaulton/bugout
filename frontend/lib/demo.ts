/**
 * Demo-site facts from Sane's GET /api/v1/auth/providers (`demo`, present only
 * when the backend runs with DEMO on). Sane's job worker resets the demo data
 * on DEMO_RESET_CRON; `reset_every_minutes` is the gap between resets.
 */
export type DemoInfo = { reset_every_minutes: number; next_reset_at: string };

/** "every 6 hours", "every hour", "every 30 minutes": how often the demo resets. */
export function resetEvery(info: DemoInfo): string {
  const minutes = info.reset_every_minutes;
  if (minutes >= 60 && minutes % 60 === 0) {
    const hours = minutes / 60;
    return hours === 1 ? "every hour" : `every ${hours} hours`;
  }
  return minutes === 1 ? "every minute" : `every ${minutes} minutes`;
}
