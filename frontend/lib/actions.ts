"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { serverApi } from "@/lib/api/server";

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME ?? "sane_session";

/** End the Sane session (204), drop the cookie, go to the login page. */
export async function signOut(): Promise<void> {
  await serverApi("/api/v1/auth/logout", { method: "POST" }).catch(() => {
    /* already signed out, or the API is down: the cookie goes either way */
  });
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/login");
}
