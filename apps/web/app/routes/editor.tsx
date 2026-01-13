import type { Route } from "./+types/editor";
import EditorWorkspace from "../components/editor-workspace";
import { useState, useEffect } from "react";
import { useSearchParams } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import type { ProjectFile } from "~/api/types";
import { authClient } from "~/utils/auth-client";
import { trackEvent } from "~/lib/posthog";

export function meta({}: Route.MetaArgs) {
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

  // Get session for triggering file refetch
  const { data: session } = authClient.useSession();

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
