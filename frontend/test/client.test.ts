import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../lib/api/client";

function respond(status: number, body?: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), { status })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends JSON with the session cookie and returns the payload", async () => {
    const fetchMock = respond(200, { ok: true });
    await expect(api("/api/v1/landmarks", { method: "POST", body: { name: "Rally" } })).resolves.toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/landmarks");
    expect(init.credentials).toBe("include");
    expect(init.body).toBe(JSON.stringify({ name: "Rally" }));
  });

  it("turns Sane's error envelope into an ApiError", async () => {
    respond(404, { error: "not_found", message: "No such place" });
    const err = (await api("/api/v1/landmarks/x").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
    expect(err.code).toBe("not_found");
    expect(err.message).toBe("No such place");
  });

  it("returns nothing for 204 No Content", async () => {
    respond(204);
    await expect(api("/api/v1/landmarks/x", { method: "DELETE" })).resolves.toBeUndefined();
  });
});
