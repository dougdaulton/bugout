"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

type Device = "full" | "tablet" | "phone";

const SIZES: Record<Device, { label: string; w: number | null; h: number | null }> = {
  phone: { label: "Phone", w: 390, h: 844 },
  tablet: { label: "Tablet", w: 834, h: 1112 },
  full: { label: "Desktop", w: null, h: null },
};

/**
 * Wraps the app with a thin footer that previews phone/tablet sizes in a desktop
 * browser. The map re-fits automatically (MapView observes its container).
 */
export function DeviceFrame({
  children,
  signOut,
  userEmail,
  isAdmin = false,
}: {
  children: React.ReactNode;
  signOut: () => Promise<void>;
  userEmail?: string | null;
  isAdmin?: boolean;
}) {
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
            <span className="mr-1 text-gray-500">Preview:</span>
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
                {SIZES[k].label}
                {SIZES[k].w ? ` · ${SIZES[k].w}×${SIZES[k].h}` : ""}
              </button>
            ))}
          </>
        ) : (
          <span className="font-semibold text-brand-700">🎒 Bugout</span>
        )}
        <div className="ml-auto flex items-center gap-2">
          {userEmail ? (
            <span className="hidden text-gray-500 sm:inline">{userEmail}</span>
          ) : null}
          {isAdmin ? (
            <Link
              href="/admin"
              title="Admin — approve members"
              aria-label="Admin"
              className="rounded-md px-2 py-1.5 text-base leading-none text-gray-600 hover:bg-gray-100"
            >
              ⚙️
            </Link>
          ) : null}
          <form action={signOut}>
            <button
              type="submit"
              className="rounded-md px-2.5 py-1.5 text-gray-600 hover:bg-gray-100"
            >
              Sign out
            </button>
          </form>
        </div>
      </footer>
    </div>
  );
}
