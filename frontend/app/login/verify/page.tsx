import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/session";

// The emailed sign-in link lands here. Mail filters open links before people
// do, so opening this page must not use up the one-time token: only the button
// (a POST) does.
export default async function VerifyPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const user = await getCurrentUser();
  if (user) redirect("/map");
  const { token } = await searchParams;
  if (!token) redirect("/login?error=Verification");

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">Bugout</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-3 text-sm text-gray-600">
          Press the button to finish signing in. The link works once.
        </p>
        <form action="/api/v1/auth/magic-link/consume" method="post" className="mt-5">
          <input type="hidden" name="token" value={token} />
          <button
            type="submit"
            className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white hover:bg-brand-700"
          >
            Sign in to Bugout
          </button>
        </form>
      </div>
    </main>
  );
}
