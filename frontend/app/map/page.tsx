import { signOut } from "@/lib/actions";
import { serverApi } from "@/lib/api/server";
import { fetchMapLayers, fetchZones } from "@/lib/api/map";
import { requireUser, signInProviders } from "@/lib/session";
import { resetEvery } from "@/lib/demo";
import type { Landmark } from "@/lib/api/landmarks";
import { MapView } from "@/components/MapView";
import { DeviceFrame } from "@/components/DeviceFrame";

export const dynamic = "force-dynamic";

export default async function MapPage() {
  const user = await requireUser();
  const [initial, zones, mapLayers, providers] = await Promise.all([
    serverApi<Landmark[]>("/api/v1/landmarks"),
    fetchZones(),
    fetchMapLayers(),
    signInProviders(),
  ]);
  // A demo site: Sane's worker wipes visitors' changes on a schedule; say how often.
  const demoReset = providers.demo ? `Data resets ${resetEvery(providers.demo)}` : null;

  return (
    <main className="h-screen w-screen overflow-hidden">
      <DeviceFrame
        signOut={signOut}
        userEmail={user.email}
        isAdmin={user.role === "admin"}
      >
        <MapView
          initialLandmarks={initial}
          currentUserId={user.id}
          isAdmin={user.role === "admin"}
          zones={zones}
          mapLayers={mapLayers}
          demoReset={demoReset}
        />
      </DeviceFrame>
    </main>
  );
}
