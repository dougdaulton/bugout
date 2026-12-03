import { describe, expect, it } from "vitest";
import en from "../messages/en.json";
import { LEVEL_GUIDE, STATUS_INFO } from "../lib/firetracker/sources";
import { severityColor } from "../lib/hazards/alerts";

const status = en.bugout.status;

describe("zone status display", () => {
  it("never shows an outage as an all-clear", () => {
    expect(status.unknown.label).not.toBe(status.none.label);
    expect(STATUS_INFO.unknown.color).not.toBe(STATUS_INFO.none.color);
    expect(status.unknown.meaning).toMatch(/can't be checked/);
    expect(status.unknown.meaning).not.toMatch(/not inside/i);
  });

  it("uses the official Spokane order and colors: green, yellow, red", () => {
    expect(LEVEL_GUIDE).toEqual(["l1", "l2", "l3"]);
    const hue = (hex: string) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
      return { r, g, b };
    };
    const l1 = hue(STATUS_INFO.l1.color);
    const l2 = hue(STATUS_INFO.l2.color);
    const l3 = hue(STATUS_INFO.l3.color);
    expect(l1.g).toBeGreaterThan(l1.r);
    expect(l2.r).toBeGreaterThan(l2.b);
    expect(l2.g).toBeGreaterThan(l2.b);
    expect(l3.r).toBeGreaterThan(l3.g);
  });

  it("names every level in its label", () => {
    expect(status.l1.label).toMatch(/Level 1/);
    expect(status.l2.label).toMatch(/Level 2/);
    expect(status.l3.label).toMatch(/Level 3/);
  });
});

describe("alert severity colors", () => {
  it("falls back to the Unknown color for a severity it doesn't know", () => {
    expect(severityColor("Severe")).not.toBe(severityColor("Unknown"));
    expect(severityColor("Something new")).toBe(severityColor("Unknown"));
  });
});
