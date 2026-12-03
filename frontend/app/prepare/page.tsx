import { requireUser } from "@/lib/session";
import { fetchZones } from "@/lib/api/map";
import { PrepareView } from "@/components/PrepareView";

export const dynamic = "force-dynamic";

export default async function PreparePage() {
  await requireUser();
  const zones = await fetchZones();
  return <PrepareView zones={zones} />;
}
