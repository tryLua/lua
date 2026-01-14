import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import Navbar from "~/components/navbar";
import Footer from "~/components/footer";
import { authClient } from "~/utils/auth-client";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import { adminPath } from "~/lib/admin-path";

type ComponentDetails = {
  offlineHtml: string;
};

export function meta() {
  return [{ title: "Component Preview - Lua" }];
}

export default function AdminComponentPreview() {
  const navigate = useNavigate();
  const params = useParams();
  const componentId = params.id;

  const { data: session, isPending } = authClient.useSession();

  const [loading, setLoading] = useState(true);
  const [adminChecking, setAdminChecking] = useState(true);
  const [adminAllowed, setAdminAllowed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [offlineHtml, setOfflineHtml] = useState<string>("");

  useEffect(() => {
    if (isPending) return;
    if (!session?.user) {
      navigate("/login");
      return;
    }
    setLoading(false);
  }, [session, isPending, navigate]);

  useEffect(() => {
    if (loading) return;
    const verifyAdmin = async () => {
      setAdminChecking(true);
      try {
        const res = await fetch("/api/admin/library/website-templates?limit=1");
        if (res.status === 403) {
          navigate("/");
          return;
        }
        setAdminAllowed(true);
      } finally {
        setAdminChecking(false);
      }
    };
    verifyAdmin();
  }, [loading, navigate]);

  useEffect(() => {
    if (loading || adminChecking || !adminAllowed) return;
    if (!componentId) return;

    const run = async () => {
      setError(null);
      try {
        const res = await fetch(
          `/api/admin/library/components/${componentId}/offline-html`,
        );
        if (!res.ok) {
          setError(await res.text());
          return;
        }
        const data = (await res.json()) as ComponentDetails;
        setOfflineHtml(data.offlineHtml || "");
      } catch (e) {
        setError(String(e));
      }
    };

    void run();
  }, [loading, adminChecking, adminAllowed, componentId]);

  if (loading || adminChecking) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-black">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-white/10 border-t-white/40" />
      </div>
    );
  }

  if (!adminAllowed) return null;

  return (
    <div className={cn("min-h-screen", tokens.colors.background.root)}>
      <Navbar />

      <main className="mx-auto w-full max-w-7xl px-6 py-6">
        <div className="mb-4 flex items-center justify-between">
          <div className="min-w-0">
            <div className="text-xs font-light text-neutral-400">
              Admin • Component preview
            </div>
            <div className="mt-1 truncate text-sm font-light text-neutral-200">
              {componentId}
            </div>
          </div>
          <button
            type="button"
            onClick={() => navigate(adminPath("components"))}
            className="border border-neutral-800 bg-neutral-950 px-3 py-2 text-xs text-neutral-200 hover:bg-neutral-900"
          >
            Back to list
          </button>
        </div>

        {error ? (
          <div className="border border-red-900/40 bg-red-950/20 p-3 text-xs text-red-200">
            {error}
          </div>
        ) : null}

        <div className="border border-neutral-800 bg-black p-3">
          <iframe
            title="component-preview-full"
            sandbox="allow-same-origin"
            className="h-[calc(100vh-260px)] w-full rounded border border-neutral-800 bg-white"
            srcDoc={offlineHtml}
          />
        </div>
      </main>

      <Footer />
    </div>
  );
}
