import type { VercelRequest, VercelResponse } from "@vercel/node";
import { query, queryString, type QueryRow, type SqlParameter } from "./_lib/db.js";
import { validateDiscordWebhook } from "./_lib/security.js";

const profileColumns = `id, email, discord_webhook_url,
  email_notifications_enabled, discord_notifications_enabled,
  track_preferences, level_preferences, target_locations,
  graduation_year, max_experience_years, excluded_keywords,
  custom_career_urls, quiet_hours_start, quiet_hours_end,
  daily_alert_cap, created_at, updated_at`;

class ValidationError extends Error {}

function requestBody(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object"
    ? value as Record<string, unknown>
    : {};
}

function stringArray(value: unknown, field: string, maximum = 100): string[] {
  if (value === undefined) return [];
  if (!Array.isArray(value) || value.length > maximum || value.some((item) => typeof item !== "string")) {
    throw new ValidationError(`${field} must be a list of at most ${maximum} strings`);
  }
  return value.map((item) => (item as string).trim()).filter(Boolean);
}

function optionalInteger(value: unknown, field: string, minimum: number, maximum: number): number | null {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "number" || !Number.isInteger(value) || value < minimum || value > maximum) {
    throw new ValidationError(`${field} must be an integer between ${minimum} and ${maximum}`);
  }
  return value;
}

function booleanValue(value: unknown, fallback: boolean): number {
  if (value === undefined) return fallback ? 1 : 0;
  if (typeof value !== "boolean") throw new ValidationError("Notification toggles must be booleans");
  return value ? 1 : 0;
}

function responseProfile(row: QueryRow): QueryRow {
  return {
    ...row,
    track_preferences: parseArray(row.track_preferences),
    level_preferences: parseArray(row.level_preferences),
    target_locations: parseArray(row.target_locations),
    excluded_keywords: parseArray(row.excluded_keywords),
    custom_career_urls: parseArray(row.custom_career_urls),
    email_notifications_enabled: Boolean(row.email_notifications_enabled),
    discord_notifications_enabled: Boolean(row.discord_notifications_enabled),
  };
}

function parseArray(value: unknown): string[] {
  if (Array.isArray(value)) return value.filter((item): item is string => typeof item === "string");
  if (typeof value !== "string") return [];
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method === "GET") {
    const userId = queryString(req.query.user_id)?.trim();
    if (!userId) return res.status(400).json({ error: "user_id is required" });
    try {
      const rows = await query(`SELECT ${profileColumns} FROM users WHERE id = $1 LIMIT 1`, [userId]);
      if (!rows[0]) return res.status(404).json({ error: "Profile not found" });
      return res.status(200).json(responseProfile(rows[0]));
    } catch {
      return res.status(500).json({ error: "Unable to load profile" });
    }
  }

  if (req.method !== "POST" && req.method !== "PUT") {
    res.setHeader("Allow", "GET, POST, PUT");
    return res.status(405).json({ error: "Method not allowed" });
  }

  try {
    const body = requestBody(req.body);
    const userId = typeof body.user_id === "string" ? body.user_id.trim() : "";
    if (!userId) return res.status(400).json({ error: "user_id is required" });

    const customCareerUrls = stringArray(body.custom_career_urls, "custom_career_urls", 5);
    const trackPreferences = stringArray(body.track_preferences, "track_preferences");
    const levelPreferences = stringArray(body.level_preferences, "level_preferences");
    const targetLocations = stringArray(body.target_locations, "target_locations");
    const excludedKeywords = stringArray(body.excluded_keywords, "excluded_keywords");
    const discordWebhook = typeof body.discord_webhook_url === "string" && body.discord_webhook_url.trim()
      ? body.discord_webhook_url.trim()
      : null;
    if (discordWebhook && !(await validateDiscordWebhook(discordWebhook))) {
      return res.status(400).json({ error: "Invalid Discord webhook URL" });
    }

    const email = typeof body.email === "string" && body.email.trim() ? body.email.trim() : null;
    if (email && email.length > 254) return res.status(400).json({ error: "email is too long" });
    const graduationYear = optionalInteger(body.graduation_year, "graduation_year", 2000, 2100);
    const maxExperienceYears = optionalInteger(body.max_experience_years, "max_experience_years", 0, 50) ?? 2;
    const quietHoursStart = optionalInteger(body.quiet_hours_start, "quiet_hours_start", 0, 23);
    const quietHoursEnd = optionalInteger(body.quiet_hours_end, "quiet_hours_end", 0, 23);
    const dailyAlertCap = optionalInteger(body.daily_alert_cap, "daily_alert_cap", 0, 1000) ?? 15;
    const now = new Date().toISOString();
    const values: SqlParameter[] = [
      userId,
      email,
      discordWebhook,
      booleanValue(body.email_notifications_enabled, true),
      booleanValue(body.discord_notifications_enabled, true),
      JSON.stringify(trackPreferences),
      JSON.stringify(levelPreferences),
      JSON.stringify(targetLocations),
      graduationYear,
      maxExperienceYears,
      JSON.stringify(excludedKeywords),
      JSON.stringify(customCareerUrls),
      quietHoursStart,
      quietHoursEnd,
      dailyAlertCap,
      now,
    ];

    const rows = await query(
      `INSERT INTO users (
         id, email, discord_webhook_url, email_notifications_enabled,
         discord_notifications_enabled, track_preferences, level_preferences,
         target_locations, graduation_year, max_experience_years,
         excluded_keywords, custom_career_urls, quiet_hours_start,
         quiet_hours_end, daily_alert_cap, created_at, updated_at
       ) VALUES (
         $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$16
       )
       ON CONFLICT (id) DO UPDATE SET
         email=EXCLUDED.email,
         discord_webhook_url=EXCLUDED.discord_webhook_url,
         email_notifications_enabled=EXCLUDED.email_notifications_enabled,
         discord_notifications_enabled=EXCLUDED.discord_notifications_enabled,
         track_preferences=EXCLUDED.track_preferences,
         level_preferences=EXCLUDED.level_preferences,
         target_locations=EXCLUDED.target_locations,
         graduation_year=EXCLUDED.graduation_year,
         max_experience_years=EXCLUDED.max_experience_years,
         excluded_keywords=EXCLUDED.excluded_keywords,
         custom_career_urls=EXCLUDED.custom_career_urls,
         quiet_hours_start=EXCLUDED.quiet_hours_start,
         quiet_hours_end=EXCLUDED.quiet_hours_end,
         daily_alert_cap=EXCLUDED.daily_alert_cap,
         updated_at=EXCLUDED.updated_at
       RETURNING ${profileColumns}`,
      values,
    );
    return res.status(200).json(responseProfile(rows[0]));
  } catch (error) {
    if (error instanceof ValidationError) {
      return res.status(400).json({ error: error.message });
    }
    return res.status(500).json({ error: "Unable to save profile" });
  }
}
