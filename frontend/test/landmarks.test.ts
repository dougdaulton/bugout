import { afterEach, describe, expect, it, vi } from "vitest";
import { landmarkStatuses } from "../lib/api/landmarks";

afterEach(() => vi.unstubAllGlobals());

describe("landmarkStatuses", () => {
  it("gives up on a request that hangs, so the map can show 'status unknown'", async () => {
    // A fetch that never answers, but stops when its signal aborts (as a browser's does).
    const hang = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(init.signal?.reason));
        })
    );
    vi.stubGlobal("fetch", hang);
    await expect(landmarkStatuses(20)).rejects.toBeDefined();
    expect(hang).toHaveBeenCalledOnce();
  });

  it("returns the statuses when the backend answers", async () => {
    const body = { statuses: {}, home: { has: false } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 })));
    await expect(landmarkStatuses()).resolves.toEqual(body);
  });
});
