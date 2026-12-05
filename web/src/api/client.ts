import type { Role } from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { error?: string } | null;
    throw new Error(body?.error || `API request failed with status ${response.status}`);
  }
  return response.json();
}

export interface JobFilters {
  userId?: string;
  track?: string;
  level?: string;
  location?: string;
  search?: string;
}

export interface UserProfile {
  id: string;
  email?: string;
  discord_webhook_url?: string | null;
  email_notifications_enabled?: boolean;
  discord_notifications_enabled?: boolean;
  track_preferences: string[];
  level_preferences: string[];
  target_locations: string[];
  graduation_year?: number | null;
  max_experience_years: number;
  excluded_keywords: string[];
  custom_career_urls: string[];
  quiet_hours_start?: number | null;
  quiet_hours_end?: number | null;
  daily_alert_cap: number;
}

export async function fetchJobs(filters: JobFilters = {}): Promise<Role[]> {
  const query = new URLSearchParams();
  if (filters.userId) query.set("user_id", filters.userId);
  if (filters.track) query.set("track", filters.track);
  if (filters.level) query.set("level", filters.level);
  if (filters.location) query.set("location", filters.location);
  if (filters.search) query.set("search", filters.search);
  const serializedQuery = query.toString();
  const suffix = serializedQuery ? `?${serializedQuery}` : "";
  return request<Role[]>(`/api/roles${suffix}`);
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

export function submitFeedback(userId: string, jobId: string, action: "relevant" | "not_relevant" | "applied") {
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
