import { Outlet, useLoaderData, useLocation } from "react-router";
import TopBanner from "~/components/top-banner";
import { isAdminPathname } from "~/lib/admin-path";

export async function loader() {
  return {
    announcement: process.env.ANNOUNCEMENT_BANNER || "",
  };
}

export default function AppLayout() {
  const { announcement } = useLoaderData<typeof loader>();
  const location = useLocation();

  // Hide banner on admin routes
  const isAdminRoute = isAdminPathname(location.pathname);

  return (
    <>
      {!isAdminRoute && <TopBanner text={announcement} />}
      <Outlet />
    </>
  );
}
