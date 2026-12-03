import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { getCurrentUser, signInProviders } from "@/lib/session";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; verify?: string }>;
}) {
  const user = await getCurrentUser();
  if (user) redirect("/map");
  const sp = await searchParams;
  const t = await getTranslations("bugout");

  // Sign-in is handled by the Python backend; these forms post straight to it
  // (proxied under /api) and it redirects back here or to /map.
  const providers = await signInProviders();
  const DEMO_MODE = providers.demo;
  const googleSignInEnabled = providers.google;
  const emailSignInEnabled = providers.email;

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">{t("app.name")}</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-1 text-sm text-gray-500">
          {DEMO_MODE ? t("login.intro.demo") : t("login.intro.signIn")}
        </p>

        {sp.error ? (
          <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {sp.error === "AccessDenied"
              ? t("login.error.accessDenied")
              : sp.error === "RateLimited"
                ? t("login.error.rateLimited")
                : sp.error === "Verification"
                  ? t("login.error.verification")
                  : t("login.error.other")}
          </p>
        ) : null}
        {sp.verify ? (
          <p className="mt-4 rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">
            {t("login.checkEmail")}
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
                {t("login.demo.enterAdmin")}
              </button>
            </form>
            <form action="/api/v1/auth/demo" method="post">
              <input type="hidden" name="username" value="user" />
              <input type="hidden" name="password" value="demo" />
              <button
                type="submit"
                className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                {t("login.demo.enterMember")}
              </button>
            </form>
            <p className="text-center text-xs text-gray-500">
              {t.rich("login.demo.logins", { b: (chunks) => <b>{chunks}</b> })}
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
                  {t("login.google")}
                </button>
              </form>
            ) : null}

            {emailSignInEnabled ? (
              <form action="/api/v1/auth/magic-link" method="post" className="space-y-2">
                <input
                  name="email"
                  type="email"
                  required
                  placeholder={t("login.email.placeholder")}
                  className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500"
                />
                <button
                  type="submit"
                  className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white hover:bg-brand-700"
                >
                  {t("login.email.submit")}
                </button>
              </form>
            ) : null}

            {!googleSignInEnabled && !emailSignInEnabled ? (
              <p className="text-sm text-gray-500">
                {t("login.noMethod")}
              </p>
            ) : null}
          </div>
        )}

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
