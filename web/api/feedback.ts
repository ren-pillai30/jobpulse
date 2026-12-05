import { randomUUID } from "node:crypto";
import type { VercelRequest, VercelResponse } from "@vercel/node";
import { query } from "./_lib/db.js";

const actions = new Set(["relevant", "not_relevant", "applied"]);

function requestBody(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object"
    ? value as Record<string, unknown>
    : {};
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }

  const body = requestBody(req.body);
  const userId = typeof body.user_id === "string" ? body.user_id.trim() : "";
  const jobId = typeof body.job_id === "string" ? body.job_id.trim() : "";
  const action = typeof body.action === "string" ? body.action : "";
  if (!userId || !jobId || !actions.has(action)) {
    return res.status(400).json({ error: "user_id, job_id, and a valid action are required" });
  }

  try {
    const rows = await query(
      `INSERT INTO feedback (id, job_id, user_id, action, created_at)
       SELECT $1, $2, $3, $4, $5
       WHERE EXISTS (SELECT 1 FROM jobs WHERE id = $2)
         AND EXISTS (SELECT 1 FROM users WHERE id = $3)
       RETURNING id`,
      [randomUUID(), jobId, userId, action, new Date().toISOString()],
    );
    if (!rows.length) return res.status(404).json({ error: "User or job not found" });
    return res.status(201).json({ ok: true });
  } catch {
    return res.status(500).json({ error: "Unable to record feedback" });
  }
}
