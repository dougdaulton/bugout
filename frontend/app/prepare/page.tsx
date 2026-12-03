import { fetchZones } from "@/lib/api/map";
import { PrepareView } from "@/components/PrepareView";

export const dynamic = "force-dynamic";

// Open to everyone: the kits and hazards are general guidance, and the
// checklist's ticks stay in the browser.
export default async function PreparePage() {
  const zones = await fetchZones();
  return <PrepareView zones={zones} />;
}
