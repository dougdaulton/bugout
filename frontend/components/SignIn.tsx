"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { api, ApiError } from "@/lib/api/client";

/**
 * The sign-in buttons that call Sane's JSON routes from the browser (through
 * the same-origin /api proxy, so Sane's session cookie lands on this site).
 * Google is a plain link: it leaves for Google and comes back to /map.
 */

/** What Sane's sign-in routes answer: the user, or "now the second step". */
type SignInResult = { two_step_required?: boolean };

const PRIMARY =
  "w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white hover:bg-brand-700 disabled:opacity-60";

/** After a sign-in route answers: the map, or the two-step page first. */
export function afterSignIn(result: SignInResult | undefined, next = "/map"): void {
  if (result?.two_step_required) {
    window.location.assign(`/login/two-step?next=${encodeURIComponent(next)}`);
  } else {
    window.location.assign(next);
  }
}

/** The string key for a failed sign-in call. */
function problem(err: unknown): "signIn.tooMany" | "signIn.failed" {
  return err instanceof ApiError && err.status === 429 ? "signIn.tooMany" : "signIn.failed";
}

/** Sane's one-click demo sign-in (demo sites only): the demo group's admin. */
export function DemoSignIn() {
  const t = useTranslations("bugout");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enter() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/auth/demo", { method: "POST" });
      window.location.assign("/map");
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "demo_not_seeded"
          ? t("signIn.demoNotSeeded")
          : t(problem(err))
      );
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <button type="button" onClick={enter} disabled={busy} className={PRIMARY}>
        {t("signIn.enterAdmin")}
      </button>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}

/** Sane's emailed sign-in link: ask for one; the email opens /auth/verify. */
export function EmailSignIn() {
  const t = useTranslations("bugout");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/auth/magic-link/request", {
        method: "POST",
        body: { email: email.trim(), next: "/map" },
      });
      setSent(true);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? t("signIn.email.invalid")
          : t(problem(err))
      );
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <p className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">
        {t("signIn.email.sent")}
      </p>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-2">
      <input
        name="email"
        type="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        placeholder={t("signIn.email.placeholder")}
        className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500"
      />
      <button type="submit" disabled={busy} className={PRIMARY}>
        {t("signIn.email.submit")}
      </button>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </form>
  );
}

/**
 * The emailed link's page. Mail filters open links before people do, so
 * opening the page must not use up the one-time token: only the button does.
 */
export function VerifyEmailLink({ token }: { token: string }) {
  const t = useTranslations("bugout");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      afterSignIn(
        await api<SignInResult>("/api/v1/auth/magic-link/verify", {
          method: "POST",
          body: { token },
        })
      );
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "signup_not_allowed"
          ? t("signIn.verify.notInvited")
          : err instanceof ApiError && [401, 404, 422].includes(err.status)
            ? t("signIn.verify.expired")
            : t(problem(err))
      );
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <button type="button" onClick={verify} disabled={busy} className={PRIMARY}>
        {t("signIn.verify.submit")}
      </button>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}

/** The second step, for an account with two-step sign-in on. */
export function TwoStepForm({ next }: { next: string }) {
  const t = useTranslations("bugout");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const value = code.trim();
    // Authenticator codes are digits; anything longer is a recovery code.
    const body = /^\d{6,8}$/.test(value) ? { code: value } : { recovery_code: value };
    try {
      await api("/api/v1/auth/two-step/verify", { method: "POST", body });
      window.location.assign(next);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? t("signIn.twoStep.wrongCode")
          : t(problem(err))
      );
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <input
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        required
        value={code}
        onChange={(e) => setCode(e.target.value)}
        placeholder={t("signIn.twoStep.placeholder")}
        className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500"
      />
      <button type="submit" disabled={busy} className={PRIMARY}>
        {t("signIn.twoStep.submit")}
      </button>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </form>
  );
}
