import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { getCurrentUser } from "@/lib/session";
import { VerifyEmailLink } from "@/components/SignIn";

// The emailed sign-in link lands here (Sane builds it as /auth/verify?token=).
// Opening the page doesn't use the one-time token; the button does.
export default async function VerifyPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const user = await getCurrentUser();
  if (user) redirect("/map");
  const { token } = await searchParams;
  if (!token) redirect("/login");
  const t = await getTranslations("bugout");

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">{t("app.name")}</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-3 text-sm text-gray-600">
          {t("verify.intro")}
        </p>
        <div className="mt-5">
          <VerifyEmailLink token={token} />
        </div>
      </div>
    </main>
  );
}
