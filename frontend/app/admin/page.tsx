import Link from "next/link";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { getFormatter, getTranslations } from "next-intl/server";
import { serverApi } from "@/lib/api/server";
import { requireUser } from "@/lib/session";

export const dynamic = "force-dynamic";

type AdminOverview = {
  ownerEmail: string | null;
  signupOpen: boolean;
  pendingInvites: { id: string; email: string; createdAt: string | null }[];
  members: {
    id: string;
    email: string | null;
    name: string | null;
    role: "admin" | "member";
    createdAt: string | null;
  }[];
  // Demo sites only: who comes through every reset, and whether you may change it.
  demoKeep?: { canSet: boolean; kept: string[] };
};

type AppConnection = {
  name: string;
  label: string;
  type: string;
  configured: boolean;
  health: "unknown" | "ok" | "degraded" | "failed" | null;
  lastUsedAt: string | null;
  updatedAt: string | null;
  seedEnv: string | null;
  editable: boolean;
};

export default async function AdminPage() {
  const me = await requireUser();
  if (me.role !== "admin") redirect("/map");

  const [overview, keys] = await Promise.all([
    serverApi<AdminOverview>("/api/v1/admin"),
    serverApi<{ connections: AppConnection[] }>("/api/v1/admin/connections"),
  ]);
  const t = await getTranslations("bugout");
  const format = await getFormatter();
  // A date in the screen's language. The server renders in UTC; a day is close enough here.
  const shortDate = (iso: string | null) =>
    iso ? format.dateTime(new Date(iso), { dateStyle: "medium" }) : "";

  // ---- server actions (the backend checks the admin role and the email) ----
  async function setKeep(formData: FormData) {
    "use server";
    const id = String(formData.get("id") ?? "");
    const keep = formData.get("keep") === "1";
    if (!id) return;
    await serverApi(`/api/v1/admin/members/${encodeURIComponent(id)}/keep-on-demo-reset`, {
      method: "PUT",
      body: { keep },
    }).catch(() => {
      /* not a Sane admin, or a demo account: nothing changes */
    });
    revalidatePath("/admin");
  }

  async function addInvite(formData: FormData) {
    "use server";
    const email = String(formData.get("email") ?? "").trim();
    if (!email) return;
    await serverApi("/api/v1/admin/invites", { method: "POST", body: { email } }).catch(
      () => {
        /* invalid email or not an admin: nothing to add */
      }
    );
    revalidatePath("/admin");
  }

  async function removeInvite(formData: FormData) {
    "use server";
    const id = String(formData.get("id") ?? "");
    if (id) {
      await serverApi(`/api/v1/admin/invites/${encodeURIComponent(id)}`, {
        method: "DELETE",
      }).catch(() => {});
    }
    revalidatePath("/admin");
  }

  async function setServiceKey(formData: FormData) {
    "use server";
    const name = String(formData.get("name") ?? "");
    const apiKey = String(formData.get("apiKey") ?? "").trim();
    if (!name || !apiKey) return;
    await serverApi(`/api/v1/admin/connections/${encodeURIComponent(name)}`, {
      method: "PUT",
      body: { apiKey },
    }).catch(() => {
      /* not an admin, or an empty key: nothing changes */
    });
    revalidatePath("/admin");
  }

  const pending = [...overview.pendingInvites].reverse();
  const userRows = [...overview.members].reverse(); // newest first, as before

  return (
    <main className="mx-auto min-h-screen max-w-2xl p-4 sm:p-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-brand-700">{t("admin.title")}</h1>
          <p className="text-sm text-gray-500">{t(overview.signupOpen ? "admin.introOpen" : "admin.intro")}</p>
        </div>
        <Link
          href="/map"
          className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm hover:bg-gray-50"
        >
          {t("common.backToMap")}
        </Link>
      </header>

      {/* Pre-approve */}
      <section className="mt-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("admin.invite.title")}
        </h2>
        <form action={addInvite} className="mt-2 flex gap-2">
          <input
            name="email"
            type="email"
            required
            placeholder={t("admin.invite.placeholder")}
            className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500"
          />
          <button
            type="submit"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            {t("admin.invite.add")}
          </button>
        </form>
        <p className="mt-1 text-xs text-gray-500">
          {t("admin.invite.help")}
        </p>
      </section>

      {/* Pending invites */}
      <section className="mt-6">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("admin.pending.title", { count: pending.length })}
        </h2>
        {pending.length === 0 ? (
          <p className="mt-2 text-sm text-gray-500">{t("admin.pending.empty")}</p>
        ) : (
          <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
            {pending.map((i) => (
              <li key={i.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="min-w-0 flex-1 truncate">{i.email}</span>
                <span className="flex-none text-xs text-gray-500">
                  {t("admin.pending.added", { date: shortDate(i.createdAt) })}
                </span>
                <form action={removeInvite} className="flex-none">
                  <input type="hidden" name="id" value={i.id} />
                  <button
                    type="submit"
                    className="rounded-md px-2 py-1 text-xs text-gray-500 hover:bg-red-50 hover:text-red-600"
                  >
                    {t("admin.pending.remove")}
                  </button>
                </form>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Members */}
      <section className="mt-6">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("admin.members.title", { count: userRows.length })}
        </h2>
        <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
          {userRows.map((u) => (
            <li key={u.id} className="flex items-center gap-3 px-3 py-2 text-sm">
              <span className="min-w-0 flex-1 truncate">
                {u.email}
                {u.email === me.email ? (
                  <span className="ml-1 text-xs text-gray-500">{t("admin.members.you")}</span>
                ) : null}
              </span>
              <span
                className={
                  "flex-none rounded-full px-2 py-0.5 text-xs font-semibold " +
                  (u.role === "admin"
                    ? "bg-brand-50 text-brand-700"
                    : "bg-gray-100 text-gray-600")
                }
              >
                {t(`role.${u.role}`)}
              </span>
              <span className="flex-none text-xs text-gray-500">
                {t("admin.members.joined", { date: shortDate(u.createdAt) })}
              </span>
              {overview.demoKeep?.canSet ? (
                <form action={setKeep} className="flex-none">
                  <input type="hidden" name="id" value={u.id} />
                  <input
                    type="hidden"
                    name="keep"
                    value={overview.demoKeep.kept.includes(u.id) ? "0" : "1"}
                  />
                  <button type="submit" className="text-xs font-medium text-brand-700 underline">
                    {overview.demoKeep.kept.includes(u.id)
                      ? t("admin.members.unkeep")
                      : t("admin.members.keep")}
                  </button>
                </form>
              ) : overview.demoKeep?.kept.includes(u.id) ? (
                <span className="flex-none text-xs text-gray-500">{t("admin.members.kept")}</span>
              ) : null}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-gray-500">
          {overview.ownerEmail
            ? t("admin.members.ownerWithEmail", { email: overview.ownerEmail })
            : t("admin.members.owner")}{" "}
          {overview.signupOpen
            ? t.rich("admin.members.signupOpen", { code: (chunks) => <code>{chunks}</code> })
            : t.rich("admin.members.allowedEmails", { code: (chunks) => <code>{chunks}</code> })}
        </p>
      </section>

      {/* Service keys: the app's Sane Connections */}
      <section className="mt-6">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          {t("admin.keys.title")}
        </h2>
        <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
          {keys.connections.map((k) => (
            <li key={`${k.type}:${k.name}`} className="px-3 py-2 text-sm">
              <div className="flex items-center gap-3">
                <span className="min-w-0 flex-1 truncate">{k.label}</span>
                <span
                  className={
                    "flex-none rounded-full px-2 py-0.5 text-xs font-semibold " +
                    (!k.configured
                      ? "bg-gray-100 text-gray-600"
                      : k.health === "failed"
                        ? "bg-red-50 text-red-700"
                        : k.health === "ok"
                          ? "bg-green-50 text-green-700"
                          : "bg-gray-100 text-gray-600")
                  }
                >
                  {!k.configured
                    ? t("admin.keys.notSet")
                    : !k.health || k.health === "unknown"
                      ? t("admin.keys.notUsed")
                      : t(`admin.keys.health.${k.health}`)}
                </span>
                {k.lastUsedAt ? (
                  <span className="flex-none text-xs text-gray-500">
                    {t("admin.keys.used", { date: shortDate(k.lastUsedAt) })}
                  </span>
                ) : null}
              </div>
              {k.editable ? (
                <form action={setServiceKey} className="mt-2 flex gap-2">
                  <input type="hidden" name="name" value={k.name} />
                  <input
                    name="apiKey"
                    type="password"
                    required
                    autoComplete="off"
                    aria-label={t("admin.keys.newKeyFor", { label: k.label })}
                    placeholder={
                      k.configured ? t("admin.keys.replacePlaceholder") : t("admin.keys.placeholder")
                    }
                    className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500"
                  />
                  <button
                    type="submit"
                    className="rounded-lg border border-gray-300 px-3 py-2 text-sm hover:bg-gray-50"
                  >
                    {k.configured ? t("admin.keys.replace") : t("admin.keys.save")}
                  </button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-gray-500">{t("admin.keys.help")}</p>
      </section>
    </main>
  );
}
