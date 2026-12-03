import { redirect } from "next/navigation";
import { signOut } from "@/lib/actions";
import { getSessionState, signInProviders } from "@/lib/session";
import { DemoSignIn, EmailSignIn } from "@/components/SignIn";
import { resetEvery } from "@/lib/demo";

// Why the visitor is back here: Sane's sign-in notices, plus Bugout's own.
const NOTICES: Record<string, string> = {
  not_a_member: "That account isn't on the invite list yet.",
  signup_closed: "That account isn't on the invite list yet.",
  oauth_cancelled: "Google sign-in was cancelled.",
  oauth_invalid: "Google sign-in expired. Please try again.",
  oauth_rejected: "Google couldn't confirm that account. Please try again.",
  account_deleted: "That account has been deleted.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ notice?: string }>;
}) {
  const session = await getSessionState();
  if (session.kind === "member") redirect("/map");
  // Signed in, but not a member of this Bugout: offer to sign out.
  const account = session.kind === "not_a_member" ? session.user : null;
  const sp = await searchParams;
  const notice = sp.notice ? (NOTICES[sp.notice] ?? "Sign-in failed. Please try again.") : null;

  // Sign-in is sane-core's (/api/v1/auth/*, proxied under /api); the page
  // shows the methods its /providers answer says are on.
  const providers = await signInProviders();
  const DEMO_MODE = providers.demo !== null;
  const googleSignInEnabled = providers.oauth.includes("google");
  const emailSignInEnabled = providers.magic_link;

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

        {notice ? (
          <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{notice}</p>
        ) : null}
        {account ? (
          <form action={signOut} className="mt-3 text-sm text-gray-600">
            Signed in as {account.email}.{" "}
            <button type="submit" className="underline">
              Sign out
            </button>
          </form>
        ) : null}

        {providers.demo ? (
          <div className="mt-6 space-y-3">
            <DemoSignIn />
            <p className="text-center text-xs text-gray-500">
              Fictional data, reset {resetEvery(providers.demo)} · you sign in as the demo
              group&apos;s admin.
            </p>
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            {googleSignInEnabled ? (
              <a
                href="/api/v1/auth/oauth/google/authorize?next=%2Fmap"
                className="block w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-center font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                Continue with Google
              </a>
            ) : null}

            {emailSignInEnabled ? <EmailSignIn /> : null}

            {!googleSignInEnabled && !emailSignInEnabled ? (
              <p className="text-sm text-gray-500">
                No sign-in method is configured. Set AUTH_GOOGLE_ID/SECRET (or
                RESEND_API_KEY) in the API&apos;s environment.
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
