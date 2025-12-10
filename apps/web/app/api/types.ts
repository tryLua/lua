export interface User {
  id: string;
  email: string;
  name?: string;
  avatar?: string;
  plan: "FREE" | "PRO";
}

export interface Project {
  id: string;
  name: string;
  description?: string;
  userId: string;
  createdAt: string;
  updatedAt: string;
  sandboxId?: string;
  sandboxUrl?: string;
  sandboxExpiresAt?: string;
}

export interface ProjectFile {
  path: string;
  content: string;
}

export interface CreateProjectRequest {
  user_id: string;
  name: string;
  description?: string;
}

export interface BillingInfo {
  credits: number;
  plan: "FREE" | "PRO";
  plan_price: number;
  plan_credits: number;
  can_buy_addon: boolean;
}

export interface Transaction {
  id: string;
  amount: number;
  type: string;
  description: string;
  createdAt: string;
  balance: number;
}

export interface CreateJobRequest {
  prompt: string;
  project_id: string;
  conversation_history?: { role: string; content: string }[];
}

export interface Job {
  job_id: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  created_at: string;
  current_step?: string;
}
