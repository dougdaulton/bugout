import { redirect } from "next/navigation";
import { getCurrentUser, signInProviders } from "@/lib/session";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; verify?: string }>;
}) {
  const user = await getCurrentUser();
  if (user) redirect("/map");
  const sp = await searchParams;

  // Sign-in is handled by the Python backend; these forms post straight to it
  // (proxied under /api) and it redirects back here or to /map.
  const providers = await signInProviders();
  const DEMO_MODE = providers.demo;
  const googleSignInEnabled = providers.google;
  const emailSignInEnabled = providers.email;

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">Bugout</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-1 text-sm text-gray-500">
          {DEMO_MODE
            ? "Demo instance — explore a fully-populated Bugout with fictional data."
            : "Sign in to manage your landmarks and evacuation status."}
        </p>

        {sp.error ? (
          <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {sp.error === "AccessDenied"
              ? "That account isn't on the invite list yet."
              : sp.error === "RateLimited"
                ? "Too many sign-in emails from here. Wait a few minutes and try again."
                : sp.error === "Verification"
                  ? "That sign-in link has expired or was already used. Ask for a new one."
                  : "Sign-in failed. Please try again."}
          </p>
        ) : null}
        {sp.verify ? (
          <p className="mt-4 rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">
            Check your email for a sign-in link.
          </p>
        ) : null}

        {DEMO_MODE ? (
          <div className="mt-6 space-y-3">
            <form action="/api/v1/auth/demo" method="post">
              <input type="hidden" name="username" value="demo" />
              <input type="hidden" name="password" value="demo" />
              <button
                type="submit"
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white hover:bg-brand-700"
              >
                Enter as Admin
              </button>
            </form>
            <form action="/api/v1/auth/demo" method="post">
              <input type="hidden" name="username" value="user" />
              <input type="hidden" name="password" value="demo" />
              <button
                type="submit"
                className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                Enter as Member
              </button>
            </form>
            <p className="text-center text-xs text-gray-500">
              Fictional demo data · logins: <b>demo</b>/<b>demo</b> (admin),{" "}
              <b>user</b>/<b>demo</b> (member)
            </p>
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            {googleSignInEnabled ? (
              <form action="/api/v1/auth/google/login" method="get">
                <input type="hidden" name="next" value="/map" />
                <button
                  type="submit"
                  className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
                >
                  Continue with Google
                </button>
              </form>
            ) : null}

            {emailSignInEnabled ? (
              <form action="/api/v1/auth/magic-link" method="post" className="space-y-2">
                <input
                  name="email"
                  type="email"
                  required
                  placeholder="you@example.com"
                  className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500"
                />
                <button
                  type="submit"
                  className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white hover:bg-brand-700"
                >
                  Email me a sign-in link
                </button>
              </form>
            ) : null}

            {!googleSignInEnabled && !emailSignInEnabled ? (
              <p className="text-sm text-gray-500">
                No sign-in method is configured. Set AUTH_GOOGLE_ID/SECRET (or
                RESEND_API_KEY) in your environment.
              </p>
            ) : null}
          </div>
        )}

        <p className="mt-6 text-center text-xs text-gray-500">
          Planning aid only — trust Alert Spokane / CodeRed &amp; Watch Duty for
          life-safety.{" "}
          <a
            href="https://srec911.maps.arcgis.com/apps/instant/lookup/index.html?appid=337af083184c474d9d9181bb44f957b0"
            target="_blank"
            rel="noopener"
            className="underline"
          >
            Official SREC evacuation map
          </a>
        </p>
      </div>
    </main>
  );
}
