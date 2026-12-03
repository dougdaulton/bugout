import { createTranslator } from "next-intl";
import { describe, expect, it } from "vitest";
import en from "../messages/en.json";
import { resetInterval } from "../lib/demo";

const at = "2026-12-03T18:00:00Z";
const t = createTranslator({ locale: "en", messages: en, namespace: "bugout" });
const every = (minutes: number) =>
  t("demo.resetEvery", resetInterval({ reset_every_minutes: minutes, next_reset_at: at }));

describe("demo reset wording", () => {
  it("says hours for whole hours, as Sane's banner does", () => {
    expect(every(360)).toBe("every 6 hours");
    expect(every(60)).toBe("every hour");
  });

  it("says minutes otherwise", () => {
    expect(every(30)).toBe("every 30 minutes");
    expect(every(90)).toBe("every 90 minutes");
    expect(every(1)).toBe("every minute");
  });
});
