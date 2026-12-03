/**
 * Demo-site facts from Sane's GET /api/v1/auth/providers (`demo`, present only
 * when the backend runs with DEMO on). Sane's job worker resets the demo data
 * on DEMO_RESET_CRON; `reset_every_minutes` is the gap between resets.
 */
export type DemoInfo = { reset_every_minutes: number; next_reset_at: string };

/**
 * How often the demo resets, as the `bugout.demo.resetEvery` message takes it:
 * whole hours as hours (as Sane's banner says it), otherwise minutes.
 */
export function resetInterval(info: DemoInfo): { unit: "hours" | "minutes"; count: number } {
  const minutes = info.reset_every_minutes;
  if (minutes >= 60 && minutes % 60 === 0) return { unit: "hours", count: minutes / 60 };
  return { unit: "minutes", count: minutes };
}
