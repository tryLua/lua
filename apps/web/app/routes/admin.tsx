import { redirect, type LoaderFunctionArgs } from "react-router";
import { authClient } from "~/utils/auth-client";
import { adminPath } from "~/lib/admin-path";

export async function loader({ request }: LoaderFunctionArgs) {
  const sessionRes = await authClient.getSession({
    fetchOptions: {
      headers: {
        cookie: request.headers.get("cookie") || "",
      },
    },
  });

  const session = sessionRes?.data;

  if (!session?.user) {
    return redirect("/login");
  }

  // Basic admin check - optional but good to have if we have a way to check on server
  // For now we redirect to templates which performs its own admin check
  return redirect(adminPath("templates"));
}

export default function AdminIndex() {
  return null;
}
