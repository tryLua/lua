import { apiClient } from "../client";
import type { Project, ProjectFile, CreateProjectRequest } from "../types";

export const projectsApi = {
  list: (userId: string) => {
    return apiClient.get<Project[]>("/api/projects", {
      params: { user_id: userId },
    });
  },

  get: (projectId: string) => {
    return apiClient.get<Project>(`/api/projects/${projectId}`);
  },

  create: (data: CreateProjectRequest) => {
    return apiClient.post<Project>("/api/projects", data);
  },

  getFiles: (projectId: string) => {
    return apiClient.get<ProjectFile[]>(`/api/projects/${projectId}/files`);
  },

  startPreview: (projectId: string) => {
    return apiClient.post<{ url: string }>(
      `/api/projects/${projectId}/preview`,
    );
  },

  getMessages: (projectId: string) => {
    return apiClient.get<any[]>(`/api/projects/${projectId}/messages`);
  },

  getActiveJob: (projectId: string) => {
    return apiClient.get<{ active_job: any }>(
      `/api/projects/${projectId}/active-job`,
    );
  },

  download: async (projectId: string) => {
    const response = await apiClient.fetch(
      `/api/projects/${projectId}/download`,
    );
    if (!response.ok) throw new Error("Download failed");
    return response.blob();
  },

  updateVisibility: (projectId: string, isPublic: boolean) => {
    return apiClient.patch<{ visibility: string; is_public: boolean }>(
      `/api/projects/${projectId}/visibility`,
      { is_public: isPublic },
    );
  },

  delete: (projectId: string) => {
    return apiClient.delete<{ message: string; project_id: string }>(
      `/api/projects/${projectId}`,
    );
  },
};
