import type { Route } from "./+types/editor";
import EditorWorkspace from "../components/editor-workspace";
import { useState, useEffect } from "react";
import { useSearchParams } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import type { ProjectFile } from "~/api/types";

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

  // Fetch existing files if projectId is present
  useEffect(() => {
    if (projectId) {
      const fetchFiles = async () => {
        try {
          const files = await projectsApi.getFiles(projectId);
          setInitialFiles(files);

          // Start Preview automatically if there are files
          if (files.length > 0) {
            setIsLoadingPreview(true);
            try {
              const data = await projectsApi.startPreview(projectId);
              if (data.url) {
                setSandboxUrl(data.url);
              }
            } catch (error) {
              console.error("Failed to start preview:", error);
            } finally {
              setIsLoadingPreview(false);
            }
          }
        } catch (error) {
          console.error("Failed to fetch files:", error);
        }
      };
      fetchFiles();
    }
  }, [projectId]);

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
