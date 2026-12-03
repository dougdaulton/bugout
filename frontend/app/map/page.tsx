import { signOut } from "@/lib/actions";
import { serverApi } from "@/lib/api/server";
import { fetchMapLayers, fetchZones } from "@/lib/api/map";
import { getSessionState, signInProviders } from "@/lib/session";
import { getTranslations } from "next-intl/server";
import { resetInterval } from "@/lib/demo";
import type { Landmark } from "@/lib/api/landmarks";
import { isMember, viewerOf } from "@/lib/viewer";
import { MapView } from "@/components/MapView";
import { DeviceFrame } from "@/components/DeviceFrame";

export const dynamic = "force-dynamic";

// Open to everyone: a visitor sees the public layers (fire, evacuation zones,
// alerts) and a prompt to sign in where their own places would be; a member
// sees their places too. Only a member's page asks for landmarks.
export default async function MapPage() {
  const viewer = viewerOf(await getSessionState());
  const member = isMember(viewer);
  const [initial, zones, mapLayers, providers] = await Promise.all([
    member ? serverApi<Landmark[]>("/api/v1/landmarks") : Promise.resolve([] as Landmark[]),
    fetchZones(),
    fetchMapLayers(),
    signInProviders(),
  ]);
  // A demo site: Sane's worker wipes visitors' changes on a schedule; say how often.
  const t = await getTranslations("bugout");
  const demoReset = providers.demo
    ? t("map.demoReset", { every: t("demo.resetEvery", resetInterval(providers.demo)) })
    : null;

  return (
    <main className="h-screen w-screen overflow-hidden">
      <DeviceFrame
        signOut={signOut}
        signedIn={member || viewer.account !== null}
        userEmail={member ? viewer.email : viewer.account?.email}
        isAdmin={member && viewer.isAdmin}
      >
        <MapView
          initialLandmarks={initial}
          viewer={viewer}
          zones={zones}
          mapLayers={mapLayers}
          demoReset={demoReset}
        />
      </DeviceFrame>
    </main>
  );
}
