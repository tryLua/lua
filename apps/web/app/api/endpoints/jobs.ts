import { apiClient } from "../client";
import type { CreateJobRequest, Job } from "../types";
import { getApiUrl } from "~/utils/config";

export const jobsApi = {
  create: (data: CreateJobRequest) => {
    return apiClient.post<Job>("/api/jobs", data);
  },

  cancel: (jobId: string) => {
    return apiClient.post<void>(`/api/jobs/${jobId}/cancel`);
  },

  getStreamUrl: (jobId: string) => {
    const apiUrl = getApiUrl();
    return `${apiUrl}/api/jobs/${jobId}/stream`;
  },
};
