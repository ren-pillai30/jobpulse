import type { FeedbackAction, Role, UserProfile } from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { error?: unknown } | null;
    const message = typeof body?.error === "string" && body.error.trim()
      ? body.error
      : `API request failed with status ${response.status}`;
    throw new Error(message);
  }
  return response.json();
}

export interface JobFilters {
  userId?: string;
  track?: string;
  level?: string;
  location?: string;
  search?: string;
  includeBaseline?: boolean;
}

export async function fetchJobs(filters: JobFilters = {}): Promise<{ roles: Role[]; showing_baseline: boolean }> {
  const query = new URLSearchParams();
  if (filters.userId) query.set("user_id", filters.userId);
  if (filters.track) query.set("track", filters.track);
  if (filters.level) query.set("level", filters.level);
  if (filters.location) query.set("location", filters.location);
  if (filters.search) query.set("search", filters.search);
  if (filters.includeBaseline !== undefined) query.set("include_baseline", String(filters.includeBaseline));
  const serializedQuery = query.toString();
  const suffix = serializedQuery ? `?${serializedQuery}` : "";
  const response = await request<{ roles: Role[]; showing_baseline: boolean }>(`/api/roles${suffix}`);
  if (!Array.isArray(response.roles)) {
    throw new Error("Roles API response did not include a roles list");
  }
  return response;
}

export function fetchProfile(userId: string): Promise<UserProfile> {
  const query = new URLSearchParams({ user_id: userId });
  return request<UserProfile>(`/api/profile?${query.toString()}`);
}

export function saveProfile(profile: UserProfile): Promise<UserProfile> {
  return request<UserProfile>("/api/profile", {
    method: "POST",
    body: JSON.stringify({ ...profile, user_id: profile.id }),
  });
}

export function submitFeedback(userId: string, jobId: string, action: FeedbackAction) {
  return request<{ ok: boolean }>("/api/feedback", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, job_id: jobId, action }),
  });
}

export function sendTestPing(userId: string, channel: "discord" | "email" | "both" = "discord") {
  return request<{ ok: boolean; channels: string[] }>("/api/test-ping", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, channel }),
  });
}
