import { getTranslations } from "next-intl/server";
import { TwoStepForm } from "@/components/SignIn";

// Sane sends an account with two-step sign-in on here after its first step.
export default async function TwoStepPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const { next } = await searchParams;
  // Only a path on this site, never another origin.
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/map";
  const t = await getTranslations("bugout");

  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-600 p-6">
      <div className="w-full max-w-sm rounded-2xl border-t-4 border-accent-400 bg-white p-7 shadow-xl">
        <h1 className="text-xl font-bold text-brand-700">{t("app.name")}</h1>
        <div className="mt-1 h-[3px] w-10 rounded-full bg-accent-400" />
        <p className="mt-3 text-sm text-gray-600">
          {t("signIn.twoStep.intro")}
        </p>
        <div className="mt-5">
          <TwoStepForm next={target} />
        </div>
      </div>
    </main>
  );
}
