import type { Route } from "./+types/editor";
import EditorWorkspace from "../components/editor-workspace";
import { useState, useEffect } from "react";
import { Loader2 } from "lucide-react";
import { useSearchParams, useNavigate } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import type { ProjectFile } from "~/api/types";
import { authClient } from "~/utils/auth-client";
import { trackEvent } from "~/lib/posthog";

export function meta({ }: Route.MetaArgs) {
  return [
    { title: "Editor | Lua" },
    { name: "description", content: "Build with AI" },
  ];
}

export default function Editor() {
  const [searchParams] = useSearchParams();
  const projectId = searchParams.get("projectId") || undefined;
  const [initialFiles, setInitialFiles] = useState<ProjectFile[]>([]);
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);

  const navigate = useNavigate();
  // Get session for triggering file refetch
  const { data: session, isPending } = authClient.useSession();

  // Auth guard: redirect to login if not authenticated
  useEffect(() => {
    if (!isPending && !session) {
      navigate("/login");
    }
  }, [session, isPending, navigate]);

  // Track editor opened
  useEffect(() => {
    trackEvent("editor_opened", {
      has_project: !!projectId,
    });
  }, [projectId]);

  // Fetch existing files if projectId is present
  // Refetch when session loads to ensure auth is ready for API calls
  useEffect(() => {
    if (projectId && session) {
      const fetchFiles = async () => {
        try {
          const files = await projectsApi.getFiles(projectId);
          setInitialFiles(files);
        } catch (error) {
          // Non-fatal: keep editor usable even if initial file fetch fails.
        }
      };
      fetchFiles();
    }
  }, [projectId, session?.user?.id]);

  // While checking auth, show nothing or a loader to prevent flash
  if (isPending) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-black">
        <Loader2 className="h-8 w-8 animate-spin text-white" />
      </div>
    );
  }

  // If no session, the useEffect will trigger redirect, so return null
  if (!session) {
    return null;
  }

  return (
    <EditorWorkspace
      projectId={projectId}
      initialFiles={initialFiles}
      sandboxUrl={sandboxUrl}
      onSandboxUrlChange={setSandboxUrl}
      isLoadingPreview={isLoadingPreview}
    />
  );
}
