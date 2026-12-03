import { redirect } from "next/navigation";
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";

/**
 * The signed-in user, from the Python backend's GET /api/v1/auth/me (Sane's
 * `me()` shape plus a role). Sessions are the backend's httpOnly cookie.
 */
export type CurrentUser = {
  id: string;
  email: string | null;
  name: string | null;
  image: string | null;
  role: "admin" | "member";
};

export async function getCurrentUser(): Promise<CurrentUser | null> {
  try {
    return await serverApi<CurrentUser>("/api/v1/auth/me");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

export async function requireUser(): Promise<CurrentUser> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}

export type Providers = { demo: boolean; google: boolean; email: boolean };

export function signInProviders(): Promise<Providers> {
  return serverApi<Providers>("/api/v1/auth/providers");
}
