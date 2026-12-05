import Link from "next/link";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { signOut } from "@/lib/actions";
import { getSessionState, signInProviders } from "@/lib/session";
import { DemoSignIn, EmailSignIn } from "@/components/SignIn";
import { resetInterval } from "@/lib/demo";

// Why the visitor is back here: Sane's sign-in notices, plus Bugout's own,
// each to its string under bugout.login.notice.
const NOTICES: Record<string, string> = {
  not_a_member: "notAMember",
  signup_closed: "notAMember",
  oauth_cancelled: "oauthCancelled",
  oauth_invalid: "oauthInvalid",
  oauth_rejected: "oauthRejected",
  account_deleted: "accountDeleted",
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
  const t = await getTranslations("bugout");
  const notice = sp.notice ? t(`login.notice.${NOTICES[sp.notice] ?? "other"}`) : null;

  // Sign-in is sane-core's (/api/v1/auth/*, proxied under /api); the page
  // shows the methods its /providers answer says are on.
  const providers = await signInProviders();
  const DEMO_MODE = providers.demo !== null;
  const googleSignInEnabled = providers.oauth.includes("google");
  const emailSignInEnabled = providers.magic_link;

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">{t("app.name")}</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-1 text-sm text-gray-500">
          {DEMO_MODE ? t("login.intro.demo") : t("login.intro.signIn")}
        </p>

        {notice ? (
          <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{notice}</p>
        ) : null}
        {account ? (
          <form action={signOut} className="mt-3 text-sm text-gray-600">
            {t("login.signedInAs", { email: account.email })}{" "}
            <button type="submit" className="underline">
              {t("common.signOut")}
            </button>
          </form>
        ) : null}

        {providers.demo ? (
          <div className="mt-6 space-y-3">
            <DemoSignIn />
            {/* A demo site turns Google on only for its kept accounts (DEMO_KEEP_ACCOUNTS). */}
            {googleSignInEnabled ? (
              <a
                href="/api/v1/auth/oauth/google/authorize?next=%2Fmap"
                className="block w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-center font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                {t("login.google")}
              </a>
            ) : null}
            <p className="text-center text-xs text-gray-500">
              {t("login.demo.note", { every: t("demo.resetEvery", resetInterval(providers.demo)) })}
            </p>
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            {googleSignInEnabled ? (
              <a
                href="/api/v1/auth/oauth/google/authorize?next=%2Fmap"
                className="block w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-center font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                {t("login.google")}
              </a>
            ) : null}

            {emailSignInEnabled ? <EmailSignIn /> : null}

            {!googleSignInEnabled && !emailSignInEnabled ? (
              <p className="text-sm text-gray-500">
                {t("login.noMethod")}
              </p>
            ) : null}
          </div>
        )}

        {/* Browsing needs no account: the map's public layers are open to everyone. */}
        <p className="mt-4 text-center text-sm">
          <Link href="/map" className="font-medium text-brand-700 underline hover:text-brand-600">
            {t("login.viewMap")}
          </Link>
        </p>

        <p className="mt-6 text-center text-xs text-gray-500">
          {t("login.disclaimer")}{" "}
          <a
            href="https://srec911.maps.arcgis.com/apps/instant/lookup/index.html?appid=337af083184c474d9d9181bb44f957b0"
            target="_blank"
            rel="noopener"
            className="underline"
          >
            {t("login.officialMap")}
          </a>
        </p>
      </div>
    </main>
  );
}
