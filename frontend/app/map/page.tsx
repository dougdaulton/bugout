import { signOut } from "@/lib/actions";
import { serverApi } from "@/lib/api/server";
import { requireUser } from "@/lib/session";
import type { Landmark } from "@/lib/api/landmarks";
import { MapView } from "@/components/MapView";
import { DeviceFrame } from "@/components/DeviceFrame";

export const dynamic = "force-dynamic";

export default async function MapPage() {
  const user = await requireUser();
  const initial = await serverApi<Landmark[]>("/api/v1/landmarks");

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
        />
      </DeviceFrame>
    </main>
  );
}
