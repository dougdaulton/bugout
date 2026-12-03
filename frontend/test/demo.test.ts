import { describe, expect, it } from "vitest";
import { resetEvery } from "../lib/demo";

const at = "2026-12-03T18:00:00Z";

describe("demo reset wording", () => {
  it("says hours for whole hours, as Sane's banner does", () => {
    expect(resetEvery({ reset_every_minutes: 360, next_reset_at: at })).toBe("every 6 hours");
    expect(resetEvery({ reset_every_minutes: 60, next_reset_at: at })).toBe("every hour");
  });

  it("says minutes otherwise", () => {
    expect(resetEvery({ reset_every_minutes: 30, next_reset_at: at })).toBe("every 30 minutes");
    expect(resetEvery({ reset_every_minutes: 90, next_reset_at: at })).toBe("every 90 minutes");
    expect(resetEvery({ reset_every_minutes: 1, next_reset_at: at })).toBe("every minute");
  });
});
