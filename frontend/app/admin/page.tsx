import Link from "next/link";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { serverApi } from "@/lib/api/server";
import { requireUser } from "@/lib/session";

export const dynamic = "force-dynamic";

type AdminOverview = {
  ownerEmail: string | null;
  pendingInvites: { id: string; email: string; createdAt: string | null }[];
  members: {
    id: string;
    email: string | null;
    name: string | null;
    role: "admin" | "member";
    createdAt: string | null;
  }[];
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

function shortDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString() : "";
}

export default async function AdminPage() {
  const me = await requireUser();
  if (me.role !== "admin") redirect("/map");

  const [overview, keys] = await Promise.all([
    serverApi<AdminOverview>("/api/v1/admin"),
    serverApi<{ connections: AppConnection[] }>("/api/v1/admin/connections"),
  ]);

  // ---- server actions (the backend checks the admin role and the email) ----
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
          <h1 className="text-xl font-bold text-brand-700">Admin · Members</h1>
          <p className="text-sm text-gray-500">
            Pre-approve who can sign in. Anyone you add here can join with that
            email; everyone else is blocked.
          </p>
        </div>
        <Link
          href="/map"
          className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm hover:bg-gray-50"
        >
          ← Map
        </Link>
      </header>

      {/* Pre-approve */}
      <section className="mt-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          Pre-approve a member
        </h2>
        <form action={addInvite} className="mt-2 flex gap-2">
          <input
            name="email"
            type="email"
            required
            placeholder="person@example.com"
            className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500"
          />
          <button
            type="submit"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Add
          </button>
        </form>
        <p className="mt-1 text-xs text-gray-500">
          They sign in with Google or an emailed link at that exact email.
          Removing a pending invite revokes access before they&apos;ve joined.
        </p>
      </section>

      {/* Pending invites */}
      <section className="mt-6">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          Pending invites ({pending.length})
        </h2>
        {pending.length === 0 ? (
          <p className="mt-2 text-sm text-gray-500">No one waiting to join.</p>
        ) : (
          <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
            {pending.map((i) => (
              <li key={i.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="min-w-0 flex-1 truncate">{i.email}</span>
                <span className="flex-none text-xs text-gray-500">
                  added {shortDate(i.createdAt)}
                </span>
                <form action={removeInvite} className="flex-none">
                  <input type="hidden" name="id" value={i.id} />
                  <button
                    type="submit"
                    className="rounded-md px-2 py-1 text-xs text-gray-500 hover:bg-red-50 hover:text-red-600"
                  >
                    Remove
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
          Members ({userRows.length})
        </h2>
        <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
          {userRows.map((u) => (
            <li key={u.id} className="flex items-center gap-3 px-3 py-2 text-sm">
              <span className="min-w-0 flex-1 truncate">
                {u.email}
                {u.email === me.email ? (
                  <span className="ml-1 text-xs text-gray-500">(you)</span>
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
                {u.role}
              </span>
              <span className="flex-none text-xs text-gray-500">
                joined {shortDate(u.createdAt)}
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-gray-500">
          The owner{overview.ownerEmail ? ` (${overview.ownerEmail})` : ""} is always admin. You can also
          pre-approve accounts via the <code>ALLOWED_EMAILS</code> env var.
        </p>
      </section>

      {/* Service keys: the app's Sane Connections */}
      <section className="mt-6">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          Service keys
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
                  {!k.configured ? "not set" : k.health === "unknown" ? "not used yet" : k.health}
                </span>
                {k.lastUsedAt ? (
                  <span className="flex-none text-xs text-gray-500">
                    used {shortDate(k.lastUsedAt)}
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
                    aria-label={`New key for ${k.label}`}
                    placeholder={k.configured ? "Paste a new key to replace it" : "Paste the key"}
                    className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500"
                  />
                  <button
                    type="submit"
                    className="rounded-lg border border-gray-300 px-3 py-2 text-sm hover:bg-gray-50"
                  >
                    {k.configured ? "Replace" : "Save"}
                  </button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-gray-500">
          Keys are stored encrypted (Sane Connections) and never shown again. Without the
          openrouteservice key, the route check draws a straight line.
        </p>
      </section>
    </main>
  );
}
