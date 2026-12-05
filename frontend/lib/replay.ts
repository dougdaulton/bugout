/**
 * The demo's Replay clock: the August 2026 Old Trails Fire, sped up.
 *
 * The backend serves one step at a time (`?view=replay&step=N`); the screens
 * hold each step for `REPLAY_STEP_MS` while the header clock runs from that
 * step's time to the next one's, then load the next step. The last step stays.
 */
import type { ReplayStep } from "@/lib/api/hazards";

/** How long each step stays on the map while the replay plays. */
export const REPLAY_STEP_MS = 5_000;

/** How often the clock moves while playing. */
export const REPLAY_TICK_MS = 250;

/** The fire's own time zone: the replay's clock reads in it, wherever the viewer is. */
export const REPLAY_TIME_ZONE = "America/Los_Angeles";

/**
 * The time the clock shows at `step`, `progress` (0 to 1) of the way to the
 * next step. On the last step it stays at that step's time.
 */
export function replayClock(steps: ReplayStep[], step: number, progress: number): number {
  if (!steps.length) return 0;
  const i = Math.min(Math.max(0, Math.trunc(step)), steps.length - 1);
  const from = Date.parse(steps[i].at);
  if (i === steps.length - 1) return from;
  const to = Date.parse(steps[i + 1].at);
  const p = Math.min(Math.max(progress, 0), 1);
  return from + (to - from) * p;
}

/** Where the replay goes after one tick: the same step further on, or the next step. */
export function advance(
  steps: number,
  step: number,
  progress: number,
  tickMs = REPLAY_TICK_MS
): { step: number; progress: number; done: boolean } {
  const last = Math.max(steps - 1, 0);
  if (step >= last) return { step: last, progress: 0, done: true };
  const next = progress + tickMs / REPLAY_STEP_MS;
  if (next < 1) return { step, progress: next, done: false };
  return { step: step + 1, progress: 0, done: step + 1 >= last };
}
