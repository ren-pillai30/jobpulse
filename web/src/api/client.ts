import type { Role } from "../types";

export async function fetchJobs(): Promise<Role[]> {
  const response = await fetch("/api/jobs");
  if (!response.ok) throw new Error("Unable to load jobs");
  return response.json();
}
