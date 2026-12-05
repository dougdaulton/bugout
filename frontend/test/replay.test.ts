import { describe, expect, it } from "vitest";
import { advance, replayClock, REPLAY_STEP_MS, REPLAY_TICK_MS } from "../lib/replay";
import type { ReplayStep } from "../lib/api/hazards";
import { viewQuery } from "../lib/api/hazards";

const steps: ReplayStep[] = [
  { at: "2026-08-01T11:59:00-07:00", kind: "reported", acres: null },
  { at: "2026-08-01T15:34:00-07:00", kind: "mapped", acres: 2335 },
  { at: "2026-08-18T18:00:00-07:00", kind: "contained", acres: 3621 },
];

describe("the replay clock", () => {
  it("runs from one step's time to the next", () => {
    expect(replayClock(steps, 0, 0)).toBe(Date.parse(steps[0].at));
    const half = (Date.parse(steps[0].at) + Date.parse(steps[1].at)) / 2;
    expect(replayClock(steps, 0, 0.5)).toBe(half);
  });

  it("stays on the last step's time", () => {
    expect(replayClock(steps, 2, 0.7)).toBe(Date.parse(steps[2].at));
    expect(replayClock(steps, 9, 0)).toBe(Date.parse(steps[2].at));
  });
});

describe("advancing the replay", () => {
  it("moves to the next step after a step's time", () => {
    const ticks = REPLAY_STEP_MS / REPLAY_TICK_MS;
    let at = { step: 0, progress: 0, done: false };
    for (let i = 0; i < ticks; i++) at = advance(steps.length, at.step, at.progress);
    expect(at.step).toBe(1);
    expect(at.done).toBe(false);
  });

  it("is done on the last step", () => {
    expect(advance(steps.length, 1, 0.99)).toEqual({ step: 2, progress: 0, done: true });
    expect(advance(steps.length, 2, 0)).toEqual({ step: 2, progress: 0, done: true });
  });
});

describe("the replay's query", () => {
  it("names the step only for the replay", () => {
    expect(viewQuery("replay", 2)).toBe("?view=replay&step=2");
    expect(viewQuery("simulated", 2)).toBe("?view=simulated");
    expect(viewQuery("live", 2)).toBe("");
  });
});
