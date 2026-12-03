"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { LanguagePicker } from "@/components/LanguagePicker";

type Device = "full" | "tablet" | "phone";

// Each size's name is `bugout.frame.device.<device>`.
const SIZES: Record<Device, { w: number | null; h: number | null }> = {
  phone: { w: 390, h: 844 },
  tablet: { w: 834, h: 1112 },
  full: { w: null, h: null },
};

/**
 * Wraps the app with a thin footer that previews phone/tablet sizes in a desktop
 * browser. The map re-fits automatically (MapView observes its container).
 */
export function DeviceFrame({
  children,
  signOut,
  signedIn = true,
  userEmail,
  isAdmin = false,
}: {
  children: React.ReactNode;
  signOut: () => Promise<void>;
  /** False for a visitor browsing signed out: the footer offers sign-in instead. */
  signedIn?: boolean;
  userEmail?: string | null;
  isAdmin?: boolean;
}) {
  const t = useTranslations("bugout");
  const [device, setDevice] = useState<Device>("full");
  // Phone/tablet preview toggles show for admins, or anyone with ?preview.
  const [previewParam, setPreviewParam] = useState(false);
  useEffect(() => {
    setPreviewParam(new URLSearchParams(window.location.search).has("preview"));
  }, []);
  const showControls = isAdmin || previewParam;
  const s = SIZES[device];
  const framed = device !== "full" && showControls;

  return (
    <div className="flex h-screen w-screen flex-col">
      <div
        className={
          "relative flex-1 " +
          (framed
            ? "flex items-center justify-center overflow-auto bg-gray-800 p-4"
            : "")
        }
      >
        <div
          className={
            framed
              ? "relative overflow-hidden rounded-[28px] border-[10px] border-gray-900 bg-white shadow-2xl"
              : "absolute inset-0"
          }
          style={framed ? { width: s.w!, height: s.h!, flex: "none" } : undefined}
        >
          {children}
        </div>
      </div>

      <footer className="flex items-center gap-1 border-t border-gray-300 bg-white px-3 py-1.5 text-xs">
        {showControls ? (
          <>
            <span className="mr-1 text-gray-500">{t("frame.preview")}</span>
            {(["phone", "tablet", "full"] as Device[]).map((k) => (
              <button
                key={k}
                onClick={() => setDevice(k)}
                className={
                  "rounded-md px-2.5 py-1.5 " +
                  (device === k
                    ? "bg-brand-600 text-white"
                    : "text-gray-600 hover:bg-gray-100")
                }
              >
                {SIZES[k].w
                  ? t("frame.deviceSize", {
                      device: t(`frame.device.${k}`),
                      // Strings, so a size never gets a thousands separator.
                      width: String(SIZES[k].w),
                      height: String(SIZES[k].h),
                    })
                  : t(`frame.device.${k}`)}
              </button>
            ))}
          </>
        ) : (
          <span className="font-semibold text-brand-700">🎒 {t("app.name")}</span>
        )}
        <div className="ml-auto flex items-center gap-2">
          <LanguagePicker />
          {userEmail ? (
            <span className="hidden text-gray-500 sm:inline">{userEmail}</span>
          ) : null}
          {isAdmin ? (
            <Link
              href="/admin"
              title={t("frame.adminTitle")}
              aria-label={t("frame.adminLabel")}
              className="rounded-md px-2 py-1.5 text-base leading-none text-gray-600 hover:bg-gray-100"
            >
              ⚙️
            </Link>
          ) : null}
          {signedIn ? (
            <form action={signOut}>
              <button
                type="submit"
                className="rounded-md px-2.5 py-1.5 text-gray-600 hover:bg-gray-100"
              >
                {t("common.signOut")}
              </button>
            </form>
          ) : (
            <Link
              href="/login"
              className="rounded-md px-2.5 py-1.5 font-medium text-brand-700 hover:bg-gray-100"
            >
              {t("common.signIn")}
            </Link>
          )}
        </div>
      </footer>
    </div>
  );
}
