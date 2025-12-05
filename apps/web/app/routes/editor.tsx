import type { Route } from "./+types/editor";
import EditorWorkspace from "../components/editor-workspace";
import { useState, useEffect } from "react";
import { useSearchParams } from "react-router";
import { getApiUrl } from "~/utils/config";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Editor | Lua" },
    { name: "description", content: "Build with AI" },
  ];
}

export default function Editor() {
  const [searchParams] = useSearchParams();
  const projectId = searchParams.get("projectId") || undefined;
  const [initialFiles, setInitialFiles] = useState<{ path: string; content: string }[]>([]);
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);

  // Fetch existing files if projectId is present
  useEffect(() => {
    if (projectId) {
      const fetchFiles = async () => {
        try {
          const apiUrl = getApiUrl();
          const response = await fetch(
            `${apiUrl}/api/projects/${projectId}/files`,
            {
              credentials: "include",
            },
          );
          if (response.ok) {
            const files = await response.json();
            setInitialFiles(files);

            // Start Preview automatically if there are files
            if (files.length > 0) {
              setIsLoadingPreview(true);
              fetch(`${apiUrl}/api/projects/${projectId}/preview`, {
                method: "POST",
                credentials: "include",
              })
                .then((res) => res.json())
                .then((data) => {
                  if (data.url) {
                    setSandboxUrl(data.url);
                  }
                })
                .catch(() => {})
                .finally(() => setIsLoadingPreview(false));
            }
          }
        } catch (error) {
          // Failed to load project files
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
