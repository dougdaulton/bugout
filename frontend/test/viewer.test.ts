import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import { isPublicPath } from "@/lib/routes";
import { isMember, viewerOf } from "@/lib/viewer";
import type { SaneUser } from "@/lib/session";

const user: SaneUser = {
  id: "u1",
  email: "maya@example.com",
  created_at: "2026-01-01T00:00:00+00:00",
  is_sane_admin: false,
  display_name: "Maya",
  preferred_language: null,
};

describe("who is looking at the map", () => {
  it("is a guest when signed out, with no account and no personal features", () => {
    const viewer = viewerOf({ kind: "signed_out" });
    expect(viewer).toEqual({ kind: "guest", account: null });
    expect(isMember(viewer)).toBe(false);
  });

  it("is a guest, with their account, when signed in but not a member", () => {
    const viewer = viewerOf({ kind: "not_a_member", user });
    expect(viewer).toEqual({ kind: "guest", account: { email: "maya@example.com" } });
    expect(isMember(viewer)).toBe(false);
  });

  it("is a member, with their id and role, when they belong", () => {
    const admin = viewerOf({ kind: "member", user: { ...user, role: "admin" } });
    expect(admin).toEqual({
      kind: "member",
      userId: "u1",
      email: "maya@example.com",
      isAdmin: true,
    });
    expect(isMember(admin)).toBe(true);
    const plain = viewerOf({ kind: "member", user: { ...user, role: "member" } });
    expect(isMember(plain) && plain.isAdmin).toBe(false);
  });
});

describe("screens a signed-out visitor may open", () => {
  it("include the map and the preparedness guide", () => {
    for (const path of ["/", "/login", "/auth/verify", "/map", "/prepare"]) {
      expect(isPublicPath(path), path).toBe(true);
    }
  });

  it("leave admin and anything else behind sign-in", () => {
    for (const path of ["/admin", "/map/extra", "/prepare-not", "/settings"]) {
      expect(isPublicPath(path), path).toBe(false);
    }
  });

  it("pass the API through: the backend checks who may call what", () => {
    expect(isPublicPath("/api/v1/landmarks")).toBe(true);
  });
});

describe("the signed-out map's wording", () => {
  const guest = en.bugout.map.guest;

  it("asks a visitor to sign in or make an account for their own places", () => {
    expect(guest.signIn).toMatch(/sign in/i);
    expect(guest.signIn).toMatch(/create an account/i);
    expect(guest.placesIntro).toMatch(/way out/);
  });

  it("keeps the planning-aid warning that every visitor sees", () => {
    expect(en.bugout.map.disclaimer).toMatch(/not<\/b> an official alert/);
  });
});
