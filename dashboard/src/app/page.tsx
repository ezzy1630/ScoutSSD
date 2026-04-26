import { DashboardApp } from "@/components/dashboard-app";
import { pickPrimaryPreparationId } from "@/lib/dashboard";
import { fetchOverviewData, fetchPreparationDetail } from "@/lib/queries";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default async function Home() {
  const overview = await fetchOverviewData();
  const primaryPreparationId = pickPrimaryPreparationId(overview);
  const initialDetail = primaryPreparationId ? await fetchPreparationDetail(primaryPreparationId) : null;

  return (
    <DashboardApp
      initialOverview={overview}
      initialDetail={initialDetail}
      initialLastUpdated={new Date().toISOString()}
    />
  );
}
