import type { VercelRequest, VercelResponse } from "@vercel/node";
import { parseJsonValue, query, queryString, type SqlParameter } from "./_lib/db.js";

const trackDefinitions = {
  swe: {
    stored: ["swe"],
    keywords: ["software engineer", "swe", "sde", "developer", "forward deployed", "member of technical staff", "mts", "intern"],
  },
  backend: {
    stored: ["backend"],
    keywords: ["backend", "back-end", "back end", "distributed systems", "systems engineer", "platform engineer", "api"],
  },
  frontend: {
    stored: ["frontend"],
    keywords: ["frontend", "front-end", "front end", "ui engineer", "react", "web developer"],
  },
  fullstack: {
    stored: ["fullstack"],
    keywords: ["full stack", "fullstack", "full-stack"],
  },
  "ai-ml": {
    stored: ["ml", "ai-ml"],
    keywords: ["ai", "ml", "machine learning", "deep learning", "llm", "nlp", "computer vision", "research engineer", "applied scientist"],
  },
  data: {
    stored: ["data"],
    keywords: ["data engineer", "data scientist", "data analyst", "analytics"],
  },
  devops: {
    stored: ["devops", "devops_sre"],
    keywords: ["devops", "sre", "site reliability", "cloud", "infrastructure", "kubernetes"],
  },
} as const;

function normalizedTrack(value: string): string {
  const normalized = value.trim().toLowerCase().replace(/[\/\s_]+/g, "-").replace(/-+/g, "-");
  if (normalized === "ml") return "ai-ml";
  if (normalized === "devops-sre") return "devops";
  return normalized;
}

function inferTrackFromTitle(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const title = value.toLowerCase();
  const inferenceOrder = ["ai-ml", "data", "fullstack", "backend", "frontend", "devops", "swe"] as const;
  for (const track of inferenceOrder) {
    const definition = trackDefinitions[track];
    if (definition.keywords.some((keyword) => title.includes(keyword))) return track === "ai-ml" ? "ml" : track === "devops" ? "devops_sre" : track;
  }
  return null;
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "GET") {
    res.setHeader("Allow", "GET");
    return res.status(405).json({ error: "Method not allowed" });
  }

  try {
    const userId = queryString(req.query.user_id)?.trim() || null;
    const includeBaseline = queryString(req.query.include_baseline) === "true";
    const parameters: SqlParameter[] = [userId];
    const conditions = ["j.status = 'OPEN'"];
    const addParameter = (value: string) => {
      parameters.push(value);
      return `$${parameters.length}`;
    };

    const track = queryString(req.query.track)?.trim();
    const level = queryString(req.query.level)?.trim();
    const location = queryString(req.query.location)?.trim();
    const search = queryString(req.query.search)?.trim().slice(0, 150);

    if (track) {
      const key = normalizedTrack(track);
      if (Object.prototype.hasOwnProperty.call(trackDefinitions, key)) {
        const definition = trackDefinitions[key as keyof typeof trackDefinitions];
        const storedValues = definition.stored.map((value) => addParameter(value)).join(", ");
        const titleMatches = definition.keywords
          .map((keyword) => `j.title ILIKE ${addParameter(`%${keyword}%`)}`)
          .join(" OR ");
        conditions.push(
          `(LOWER(TRIM(COALESCE(j.detected_track, ''))) IN (${storedValues}) OR
            ((j.detected_track IS NULL OR j.detected_track = '') AND (${titleMatches})))`,
        );
      } else {
        conditions.push(`LOWER(TRIM(COALESCE(j.detected_track, ''))) = ${addParameter(key)}`);
      }
    }
    if (level) conditions.push(`j.detected_level = ${addParameter(level)}`);
    if (location) {
      const locationParam = addParameter(`%${location}%`);
      conditions.push(`(j.location_raw ILIKE ${locationParam} OR j.normalized_locations ILIKE ${locationParam})`);
    }
    if (search) {
      const searchParam = addParameter(`%${search}%`);
      conditions.push(`(j.title ILIKE ${searchParam} OR COALESCE(NULLIF(j.company, ''), src.company_name, '') ILIKE ${searchParam} OR COALESCE(j.description_text, '') ILIKE ${searchParam})`);
    }

    const selectRoles = `SELECT j.id, j.title,
              COALESCE(NULLIF(j.company, ''), src.company_name, '') AS company,
              j.location_raw, j.normalized_locations,
              j.apply_url, j.description_text, j.detected_track, j.detected_level,
              j.min_experience_years, j.is_remote, j.last_seen_at, j.stipend_ctc_info,
              j.is_baseline, j.first_seen_at,
              COALESCE(s.two_sentence_summary, '') AS two_sentence_summary,
              COALESCE(s.key_requirements, '[]') AS key_requirements,
              a.match_score, COALESCE(f.action, '') AS user_decision
       FROM jobs j
       LEFT JOIN sources src ON src.id = j.source_id
       LEFT JOIN summaries s ON s.job_id = j.id
       LEFT JOIN users u ON u.id = $1
       LEFT JOIN LATERAL (
         SELECT match_score FROM alerts
         WHERE job_id = j.id AND user_id = u.id
         ORDER BY created_at DESC LIMIT 1
       ) a ON TRUE
       LEFT JOIN LATERAL (
         SELECT action FROM feedback
         WHERE job_id = j.id AND user_id = u.id
         ORDER BY created_at DESC LIMIT 1
       ) f ON TRUE`;
    const filterSql = conditions.join(" AND ");
    const fetchByBaseline = (isBaseline: boolean) => query(
      `${selectRoles}
       WHERE ${filterSql} AND COALESCE(j.is_baseline, 0) = ${isBaseline ? 1 : 0}
       ORDER BY ${isBaseline ? "j.first_seen_at DESC" : "a.match_score DESC NULLS LAST, j.last_seen_at DESC"}
       LIMIT ${isBaseline ? 60 : 200}`,
      parameters,
    );

    const roles = await fetchByBaseline(false);
    let baselineRoles = includeBaseline ? await fetchByBaseline(true) : [];
    if (!roles.length && !includeBaseline) {
      const freshRoles = await query(
        "SELECT 1 FROM jobs WHERE status='OPEN' AND COALESCE(is_baseline, 0)=0 LIMIT 1",
        [],
      );
      if (!freshRoles.length) baselineRoles = await fetchByBaseline(true);
    }

    return res.status(200).json({
      roles: [...roles, ...baselineRoles].map((role) => ({
        ...role,
        detected_track: role.detected_track || inferTrackFromTitle(role.title),
        is_baseline: Boolean(role.is_baseline),
        normalized_locations: parseJsonValue(role.normalized_locations),
        key_requirements: parseJsonValue(role.key_requirements),
      })),
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unable to load roles";
    return res.status(500).json({ error: message });
  }
}
