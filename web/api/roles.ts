import type { VercelRequest, VercelResponse } from "@vercel/node";
import { parseJsonValue, query, queryString, type SqlParameter } from "./_lib/db.js";

const trackDefinitions = {
  swe: {
    stored: ["swe"],
    keywords: ["software engineer", "swe", "sde", "developer", "forward deployed", "member of technical staff", "mts", "systems engineer", "application engineer"],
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

const sweEngineeringPattern = String.raw`\y(${trackDefinitions.swe.keywords.join("|")})\y`;
const sweEngineeringTitleRegex = new RegExp(
  `(?:^|[^a-zA-Z])(?:${trackDefinitions.swe.keywords.join("|")})(?:$|[^a-zA-Z])`,
  "i",
);
const miscellaneousKeywords = [
  "product", "product ops", "design", "designer", "ui/ux", "ux", "operations", "finance",
  "legal", "marketing", "sales", "human resources", "social media", "content",
  "account executive", "recruiter", "clinical", "hardware", "mechanical", "customer success",
  "recruiting", "talent", "program manager", "project manager", "business", "supply chain",
  "medical", "nurse", "physician",
];
const sweExcludedKeywords = [
  "social media", "content", "marketing", "sales", "account executive", "recruiter", "hr",
  "operations", "product ops", "finance", "legal", "customer success",
];
const sweExcludedPattern = String.raw`\y(${sweExcludedKeywords.join("|")})\y`;
const sweExcludedTitleRegex = new RegExp(
  `(?:^|[^a-zA-Z])(?:${sweExcludedKeywords.join("|")})(?:$|[^a-zA-Z])`,
  "i",
);
const technicalTrackValues = [
  "swe", "backend", "frontend", "fullstack", "ml", "ai-ml", "data", "devops", "devops_sre",
];
const technicalTitleKeywords = [...new Set(Object.values(trackDefinitions).flatMap(({ keywords }) => keywords))];
const locationText = "CONCAT_WS(' ', COALESCE(j.location_raw, ''), COALESCE(j.normalized_locations, ''))";
const locationAndTitleText = `CONCAT_WS(' ', COALESCE(j.location_raw, ''), COALESCE(j.normalized_locations, ''), COALESCE(j.title, ''))`;
const indiaCityPattern = String.raw`\y(bengaluru|bangalore|chennai|hyderabad|pune|mumbai|delhi|noida|gurugram|gurgaon|ncr|kolkata|ahmedabad|kochi|coimbatore|trivandrum|thiruvananthapuram)\y`;
const indiaCountryPattern = "(^|[^a-zA-Z])india([^a-zA-Z]|$)";
const restrictedIndiaPattern = String.raw`\y(us|usa|united states|indiana|north america|canada|uk|europe|emea|federal)\y|u\.s\.|\ytri[- ]state\y`;
const indiaEligibleLocation = `(${locationText} ~* '${indiaCityPattern}' OR ${locationText} ~* '${indiaCountryPattern}')`;
const isIndiaExpression = `(
  ${indiaEligibleLocation}
  AND NOT (${locationAndTitleText} ~* '${restrictedIndiaPattern}')
)`;

function normalizedTrack(value: string): string {
  const normalized = value.trim().toLowerCase().replace(/[\/\s_]+/g, "-").replace(/-+/g, "-");
  if (normalized === "ml") return "ai-ml";
  if (normalized === "devops-sre") return "devops";
  return normalized;
}

function titleMatchesKeywords(title: string, keywords: readonly string[]): boolean {
  const normalizedTitle = title.toLowerCase();
  return keywords.some((keyword) => normalizedTitle.includes(keyword));
}

function titleHasExcludedRoleKeyword(title: string): boolean {
  return sweExcludedTitleRegex.test(title);
}

function inferTrackFromTitle(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const title = value.toLowerCase();
  if (titleHasExcludedRoleKeyword(title)) return "miscellaneous";
  if (
    titleMatchesKeywords(title, miscellaneousKeywords)
    && !titleMatchesKeywords(title, technicalTitleKeywords)
  ) {
    return "miscellaneous";
  }
  const inferenceOrder = ["ai-ml", "data", "fullstack", "backend", "frontend", "devops", "swe"] as const;
  for (const track of inferenceOrder) {
    const definition = trackDefinitions[track];
    const matches = track === "swe"
      ? sweEngineeringTitleRegex.test(title)
      : definition.keywords.some((keyword) => title.includes(keyword));
    if (matches) return track === "ai-ml" ? "ml" : track === "devops" ? "devops_sre" : track;
  }
  return "miscellaneous";
}

function displayTrack(storedValue: unknown, title: unknown): string {
  const inferred = inferTrackFromTitle(title);
  if (
    inferred === "miscellaneous"
    && typeof title === "string"
    && (
      titleHasExcludedRoleKeyword(title)
      || (
        titleMatchesKeywords(title, miscellaneousKeywords)
        && !titleMatchesKeywords(title, technicalTitleKeywords)
      )
    )
  ) {
    return inferred;
  }
  if (typeof storedValue === "string" && storedValue.trim()) {
    const stored = storedValue.trim().toLowerCase();
    if (stored === "swe") return inferred || "miscellaneous";
    return technicalTrackValues.includes(stored) ? stored : inferred || "miscellaneous";
  }
  return inferred || "miscellaneous";
}

function titleKeywordCondition(
  keywords: readonly string[],
  addParameter: (value: string) => string,
): string {
  return keywords
    .map((keyword) => `COALESCE(j.title, '') ILIKE ${addParameter(`%${keyword}%`)}`)
    .join(" OR ");
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "GET") {
    res.setHeader("Allow", "GET");
    return res.status(405).json({ error: "Method not allowed" });
  }

  try {
    const userId = queryString(req.query.user_id)?.trim() || null;
    const includeBaselineValue = queryString(req.query.include_baseline);
    const includeBaseline = includeBaselineValue === "true";
    const baselineExplicitlyDisabled = includeBaselineValue === "false";
    const parameters: SqlParameter[] = [userId];
    const conditions: string[] = [];
    const addCondition = (condition: string) => conditions.push(`(${condition})`);
    addCondition("j.status = 'OPEN'");
    const addParameter = (value: string) => {
      parameters.push(value);
      return `$${parameters.length}`;
    };

    const track = queryString(req.query.track)?.trim();
    const level = queryString(req.query.level)?.trim();
    const location = queryString(req.query.location)?.trim();
    const search = queryString(req.query.search)?.trim().slice(0, 150);
    let searchPrefixParameter: string | null = null;

    if (track) {
      const key = normalizedTrack(track);
      if (key === "miscellaneous") {
        const technicalStoredValues = technicalTrackValues
          .map((value) => addParameter(value))
          .join(", ");
        const technicalTitleMatches = titleKeywordCondition(technicalTitleKeywords, addParameter);
        const miscellaneousTitleMatches = `(${titleKeywordCondition(miscellaneousKeywords, addParameter)} OR COALESCE(j.title, '') ~* '\\yhr\\y')`;
        addCondition(
          `((${miscellaneousTitleMatches}) AND NOT (${technicalTitleMatches}) OR
            (LOWER(TRIM(COALESCE(j.detected_track, ''))) NOT IN (${technicalStoredValues})
             AND NOT (${technicalTitleMatches})))`,
        );
      } else if (key === "swe") {
        addCondition(
          `(COALESCE(j.title, '') ~* '${sweEngineeringPattern}' AND NOT (COALESCE(j.title, '') ~* '${sweExcludedPattern}'))`,
        );
      } else if (Object.prototype.hasOwnProperty.call(trackDefinitions, key)) {
        const definition = trackDefinitions[key as keyof typeof trackDefinitions];
        const storedValues = definition.stored.map((value) => addParameter(value)).join(", ");
        const titleMatches = titleKeywordCondition(definition.keywords, addParameter);
        addCondition(
          `(LOWER(TRIM(COALESCE(j.detected_track, ''))) IN (${storedValues}) OR (${titleMatches}))`,
        );
      } else {
        addCondition(`LOWER(TRIM(COALESCE(j.detected_track, ''))) = ${addParameter(key)}`);
      }
    }
    if (level && (level === "internships" || level.startsWith("intern"))) {
      addCondition(`COALESCE(j.title, '') ~* '\\y(intern|internship|co-op|coop|trainee|apprentice)\\y'`);
    } else if (level === "new_grad" || level === "new grad" || level === "entry") {
      addCondition(
        `(LOWER(COALESCE(j.detected_level, '')) IN ('new_grad', 'new grad', 'entry', 'junior')
          OR COALESCE(j.title, '') ~* '\\y(new grad|graduate|entry level|entry-level|junior|associate|sde[- ]?1|swe[- ]?1|engineer i)\\y')`,
      );
    } else if (level) {
      addCondition(`LOWER(COALESCE(j.detected_level, '')) = ${addParameter(level.toLowerCase())}`);
    }
    if (location) {
      const locationColumns = ["j.location_raw", "j.normalized_locations"];
      if (normalizedTrack(location) === "remote-india" || location.toLowerCase() === "remote india") {
        const remoteIndicator = [
          ...locationColumns.map((column) => `COALESCE(${column}, '') ILIKE '%remote%'`),
          "COALESCE(j.title, '') ILIKE '%remote%'",
        ].join(" OR ");
        addCondition(`((${remoteIndicator}) AND ${indiaEligibleLocation} AND NOT (${locationAndTitleText} ~* '${restrictedIndiaPattern}'))`);
      } else if (location.toLowerCase() === "all india" || location.toLowerCase() === "within india") {
        addCondition(isIndiaExpression);
      } else {
        const cityKeywords = location.toLowerCase() === "bengaluru"
          ? ["Bengaluru", "Bangalore"]
          : location.toLowerCase() === "delhi ncr"
            ? ["Delhi", "Gurgaon", "Gurugram", "Noida", "NCR"]
            : [location];
        const cityMatches = locationColumns.flatMap((column) =>
          cityKeywords.map((city) => `COALESCE(${column}, '') ILIKE ${addParameter(`%${city}%`)}`),
        );
        addCondition(`(${cityMatches.join(" OR ")})`);
      }
    }
    if (search) {
      const searchParam = addParameter(`%${search}%`);
      searchPrefixParameter = addParameter(`${search}%`);
      addCondition(`(j.title ILIKE ${searchParam} OR COALESCE(NULLIF(j.company, ''), src.company_name, '') ILIKE ${searchParam} OR COALESCE(j.description_text, '') ILIKE ${searchParam})`);
    }

    const selectRoles = `SELECT j.id, j.title,
              ${isIndiaExpression} AS is_india,
              COALESCE(NULLIF(j.company, ''), src.company_name, '') AS company,
              j.location_raw, j.normalized_locations,
              j.apply_url, j.description_text, j.detected_track, j.detected_level,
              j.min_experience_years, j.is_remote, j.last_seen_at, j.stipend_ctc_info,
              j.is_baseline, j.first_seen_at,
              j.first_seen_at AS display_timestamp,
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
    const searchOrderBy = searchPrefixParameter
      ? `(COALESCE(NULLIF(j.company, ''), src.company_name, '') ILIKE ${searchPrefixParameter} OR COALESCE(j.title, '') ILIKE ${searchPrefixParameter}) DESC, `
      : "";
    const fetchByBaseline = (isBaseline: boolean) => query(
      `${selectRoles}
       WHERE ${filterSql} AND COALESCE(j.is_baseline, 0) = ${isBaseline ? 1 : 0}
       ORDER BY ${searchOrderBy}${isBaseline
         ? "is_india DESC, j.first_seen_at DESC"
         : `${!location || location.toLowerCase() === "all" ? "is_india DESC, " : ""}a.match_score DESC NULLS LAST, COALESCE(j.first_seen_at, j.last_seen_at) DESC`}
       LIMIT ${isBaseline ? 60 : 200}`,
      parameters,
    );

    const roles = await fetchByBaseline(false);
    let baselineRoles = includeBaseline ? await fetchByBaseline(true) : [];
    if (!roles.length && !includeBaseline && !baselineExplicitlyDisabled) {
      baselineRoles = await fetchByBaseline(true);
    }

    return res.status(200).json({
      roles: [...roles, ...baselineRoles].map((role) => ({
        ...role,
        detected_track: displayTrack(role.detected_track, role.title),
        is_baseline: Boolean(role.is_baseline),
        normalized_locations: parseJsonValue(role.normalized_locations),
        key_requirements: parseJsonValue(role.key_requirements),
      })),
      showing_baseline: baselineRoles.length > 0,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unable to load roles";
    return res.status(500).json({ error: message });
  }
}
