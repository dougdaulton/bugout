import { requireUser } from "@/lib/session";
import { PrepareView } from "@/components/PrepareView";

export const dynamic = "force-dynamic";

export default async function PreparePage() {
  await requireUser();
  return <PrepareView />;
}
