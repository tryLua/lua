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
  visibility: "PUBLIC" | "PRIVATE";
  isPaid: boolean;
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
  total_credits_used?: number;
}

export interface Transaction {
  id: string;
  amount: number;
  type: string;
  description: string;
  createdAt: string;
  balance: number;
  modelUsed?: string;
}

export interface ReferenceImage {
  data_url: string;
  name?: string;
}

export interface CreateJobRequest {
  prompt: string;
  project_id: string;
  conversation_history?: { role: string; content: string; imageUrls?: string[] }[];
  selected_components?: Component[];
  reference_images?: ReferenceImage[];
}

export interface Job {
  job_id: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  created_at: string;
  current_step?: string;
}

export interface Component {
  id: string;
  category:
    | "HERO"
    | "FEATURE"
    | "CTA"
    | "SOCIAL_PROOF"
    | "NAV"
    | "FOOTER"
    | "PRICING"
    | "FAQ";
  layout:
    | "CENTER"
    | "SPLIT_LEFT"
    | "SPLIT_RIGHT"
    | "GRID_2"
    | "GRID_3"
    | "GRID_4"
    | "BENTO"
    | "LIST"
    | "MASONRY";
  style:
    | "MINIMAL"
    | "CORPORATE"
    | "NEOBRUTALISM"
    | "GLASSMORPHIC"
    | "WEB3_FUTURISTIC"
    | "CLASSIC";
  theme: "LIGHT" | "DARK" | "BOTH";
  screenshot?: string; // Screenshot URL from GCP
  variantName: string;
  visualDensity: "LOW" | "MEDIUM" | "HIGH";
  hasImage: boolean;
  hasVideo: boolean;
  hasForm: boolean;
  hasBackgroundPattern: boolean;
  reactCode: string;
  description?: string;
  tags: string[];
  savedAt?: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface ComponentsResponse {
  components: Component[];
  total: number;
  limit: number;
  offset: number;
}
