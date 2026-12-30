import axios from "axios";
import type {
  AdminAnalytics,
  AuditLogData,
  BenchmarkReport,
  FullResult,
  ImageRecord,
  LanguageChoice,
  LLMStatus,
  PipelineConfigId,
  QueryCreateResponse,
  QueryStatus,
  TokenResponse,
  User,
} from "../types/api";

const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || "";

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 60000,
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("omnimed_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function resolveApiUrl(path: string): string {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE}${path}`;
}

export const omnimedApi = {
  async health() {
    const { data } = await apiClient.get("/api/health");
    return data;
  },

  async getLlmStatus(): Promise<LLMStatus> {
    const { data } = await apiClient.get("/api/llm/status");
    return data;
  },

  async getAdminAnalytics(): Promise<AdminAnalytics> {
    const { data } = await apiClient.get("/api/admin/analytics");
    return data;
  },

  async register(name: string, email: string, password: string): Promise<TokenResponse> {
    const { data } = await apiClient.post("/api/auth/register", { name, email, password });
    localStorage.setItem("omnimed_token", data.access_token);
    return data;
  },

  async login(email: string, password: string): Promise<TokenResponse> {
    const { data } = await apiClient.post("/api/auth/login", { email, password });
    localStorage.setItem("omnimed_token", data.access_token);
    return data;
  },

  async me(): Promise<User> {
    const { data } = await apiClient.get("/api/auth/me");
    return data;
  },

  logout() {
    localStorage.removeItem("omnimed_token");
  },

  async createQuery(payload: {
    text: string;
    language: LanguageChoice;
    config_id: PipelineConfigId;
    image_present: boolean;
  }): Promise<QueryCreateResponse> {
    const { data } = await apiClient.post("/api/queries", payload);
    return data;
  },

  async uploadImage(queryId: string, file: File, consent: boolean): Promise<ImageRecord> {
    const form = new FormData();
    form.append("file", file);
    form.append("consent", consent ? "true" : "false");
    const { data } = await apiClient.post(`/api/queries/${queryId}/image`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },

  async reviewImage(
    queryId: string,
    payload: { reviewed_description?: string; action: "confirm" | "skip_uncorrected" }
  ): Promise<ImageRecord> {
    const { data } = await apiClient.put(`/api/queries/${queryId}/image/review`, payload);
    return data;
  },

  async deleteImage(queryId: string): Promise<{ deleted: boolean; file_wiped: boolean }> {
    const { data } = await apiClient.delete(`/api/queries/${queryId}/image`);
    return data;
  },

  async processQuery(queryId: string, configId?: PipelineConfigId, imageCondition?: string): Promise<FullResult> {
    const { data } = await apiClient.post(`/api/queries/${queryId}/process`, {
      config_id: configId || null,
      image_condition: imageCondition || null,
    });
    return data;
  },

  async getStatus(queryId: string): Promise<QueryStatus> {
    const { data } = await apiClient.get(`/api/queries/${queryId}/status`);
    return data;
  },

  async getResult(queryId: string): Promise<FullResult> {
    const { data } = await apiClient.get(`/api/queries/${queryId}`);
    return data;
  },

  async listAuditLogs(params?: {
    red_flag_only?: boolean;
    abstained_only?: boolean;
    config_id?: string;
    limit?: number;
  }): Promise<{ total: number; items: AuditLogData[] }> {
    const { data } = await apiClient.get("/api/audit", { params });
    return data;
  },

  async getReferenceBenchmark(): Promise<BenchmarkReport> {
    const { data } = await apiClient.get("/api/evaluation/reference");
    return data;
  },

  async getLatestLiveEvaluation(): Promise<BenchmarkReport & { available: boolean; message?: string }> {
    const { data } = await apiClient.get("/api/evaluation/live/latest");
    return data;
  },

  async runLiveEvaluation(mode: "quick" | "full" = "quick"): Promise<BenchmarkReport> {
    const { data } = await apiClient.post("/api/evaluation/live/run", {
      mode,
      configs: ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7"],
    });
    return data;
  },

  async getKgStats() {
    const { data } = await apiClient.get("/api/evaluation/kg-stats");
    return data;
  },
};
