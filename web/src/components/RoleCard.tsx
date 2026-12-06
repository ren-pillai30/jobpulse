import { ArrowUpRight, Check, Clock3, MapPin, Sparkles } from "lucide-react";
import type { FeedbackAction, Role } from "../types";

interface RoleCardProps {
  role: Role;
  missingSkills?: string[];
  selectedFeedback?: FeedbackAction;
  feedbackPending?: boolean;
  onFeedback?: (role: Role, action: FeedbackAction) => void;
}

const trackNames: Record<string, string> = {
  swe: "SWE",
  backend: "Backend",
  frontend: "Frontend",
  fullstack: "Fullstack",
  ml: "AI / ML",
  "ai-ml": "AI / ML",
  data: "Data",
  devops: "DevOps",
  "devops-sre": "DevOps",
  devops_sre: "DevOps",
  miscellaneous: "Miscellaneous",
  security: "Security",
  mobile: "Mobile",
};

const levelNames: Record<string, string> = {
  intern_summer: "Summer intern",
  intern_6m_ppo: "6M + PPO",
  new_grad: "New grad",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
};

const nonEngineeringTitleRegex = /(?:^|[^a-z])(?:social media|content|marketing|sales|account executive|recruiter|hr|operations|product ops|finance|legal|customer success)(?:$|[^a-z])/i;
const internshipTitleRegex = /\b(?:intern|internship|co-op|coop|trainee|apprentice)\b/i;
const sweEngineeringTitleRegex = /(?:^|[^a-z])(?:software engineer|swe|sde|developer|forward deployed|member of technical staff|mts|systems engineer|application engineer)(?:$|[^a-z])/i;

const feedbackOptions: { action: FeedbackAction; label: string }[] = [
  { action: "relevant", label: "Relevant" },
  { action: "not_relevant", label: "Not relevant" },
  { action: "applied", label: "Applied" },
];

function requirements(value: Role["key_requirements"]): string[] {
  if (Array.isArray(value)) return value;
  if (!value) return [];
  try {
    const parsed: unknown = JSON.parse(value);
    if (Array.isArray(parsed)) return parsed.filter((item): item is string => typeof item === "string");
  } catch {
    return value.split(/\r?\n/).map((item) => item.replace(/^[\s-*•]+/, "").trim()).filter(Boolean);
  }
  return [];
}

function locationNames(role: Role): string[] {
  if (Array.isArray(role.normalized_locations)) return role.normalized_locations;
  if (role.normalized_locations) {
    try {
      const parsed: unknown = JSON.parse(role.normalized_locations);
      if (Array.isArray(parsed)) return parsed.filter((item): item is string => typeof item === "string");
    } catch {
      return [role.normalized_locations];
    }
  }
  return role.location_raw ? [role.location_raw] : ["Location unspecified"];
}

function relativeTime(timestamp?: string | null): string {
  if (!timestamp) return "Recently added";
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return "Recently added";
  const hours = Math.max(0, Math.floor((Date.now() - date.getTime()) / 3_600_000));
  if (hours < 1) return "Just now";
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

function inferTrackFromTitle(title: string): string | null {
  const normalized = title.toLowerCase();
  if (nonEngineeringTitleRegex.test(title)) return "miscellaneous";
  const inferenceOrder: [string, string[]][] = [
    ["ml", ["ai", "ml", "machine learning", "deep learning", "llm", "nlp", "computer vision", "research engineer", "applied scientist"]],
    ["data", ["data engineer", "data scientist", "data analyst", "analytics"]],
    ["fullstack", ["full stack", "fullstack", "full-stack"]],
    ["backend", ["backend", "back-end", "back end", "distributed systems", "systems engineer", "platform engineer", "api"]],
    ["frontend", ["frontend", "front-end", "front end", "ui engineer", "react", "web developer"]],
    ["devops_sre", ["devops", "sre", "site reliability", "cloud", "infrastructure", "kubernetes"]],
    ["swe", ["software engineer", "swe", "sde", "developer", "forward deployed", "member of technical staff", "mts", "systems engineer", "application engineer"]],
  ];
  const match = inferenceOrder.find(([track, keywords]) =>
    track === "swe"
      ? sweEngineeringTitleRegex.test(title)
      : keywords.some((keyword) => normalized.includes(keyword)),
  );
  return match?.[0] ?? "miscellaneous";
}

function matchBadge(score?: number | null) {
  if (score === null || score === undefined) {
    return <span className="match-pill border-zinc-700 bg-zinc-900 text-zinc-400">Unscored</span>;
  }
  const percent = Math.round(score <= 1 ? score * 100 : score);
  const tone = percent >= 90
    ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-300"
    : percent >= 75
      ? "border-cyan-500/25 bg-cyan-500/10 text-cyan-300"
      : "border-zinc-700 bg-zinc-900 text-zinc-300";
  return <span className={`match-pill ${tone}`}>{percent}% <span className="font-sans font-medium">Match</span></span>;
}

export function RoleCard({
  role,
  missingSkills = [],
  selectedFeedback,
  feedbackPending = false,
  onFeedback,
}: RoleCardProps) {
  const roleRequirements = requirements(role.key_requirements).slice(0, 5);
  const locations = locationNames(role);
  const detectedTrack = role.detected_track?.toLowerCase();
  const inferredTrack = inferTrackFromTitle(role.title);
  const track = detectedTrack === "swe" && inferredTrack === "miscellaneous"
    ? trackNames.miscellaneous
    : detectedTrack
      ? trackNames[detectedTrack] || role.detected_track
      : inferredTrack;
  const internshipLevel = ["internship", "intern_summer", "intern_6m_ppo"].includes(role.detected_level || "");
  const level = role.detected_level && (!internshipLevel || internshipTitleRegex.test(role.title))
    ? levelNames[role.detected_level] || role.detected_level
    : null;

  return (
    <article className="group flex min-h-[350px] w-full min-w-0 flex-col rounded-2xl border border-zinc-800 bg-[#111114] p-4 transition duration-200 hover:-translate-y-0.5 hover:border-zinc-700 hover:shadow-[0_12px_42px_rgba(0,0,0,0.28)] sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="mb-2 flex items-center gap-2">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg border border-zinc-800 bg-zinc-900 text-[11px] font-bold text-emerald-300">
              {role.company.slice(0, 1).toUpperCase()}
            </span>
            <span className="min-w-0 break-words text-sm font-semibold text-zinc-300 [overflow-wrap:anywhere]">{role.company}</span>
          </div>
          <h2 className="min-w-0 text-lg font-bold leading-snug tracking-tight text-white [overflow-wrap:anywhere]">{role.title}</h2>
        </div>
        <div className="shrink-0">{matchBadge(role.match_score)}</div>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {locations.slice(0, 2).map((location) => (
          <span key={location} className="meta-chip text-zinc-300">
            <MapPin size={12} className="text-emerald-400" />
            {location}
          </span>
        ))}
        {track && <span className="meta-chip">{track}</span>}
        {level && <span className="meta-chip">{level}</span>}
        {role.stipend_ctc_info && (
          <span className="meta-chip border-emerald-500/20 text-emerald-300">{role.stipend_ctc_info}</span>
        )}
        {role.is_baseline && (
          <span className="meta-chip border-amber-500/20 text-amber-300">Baselined</span>
        )}
        <span className="meta-chip font-mono text-[10px]">
          <Clock3 size={12} />
          {relativeTime(role.last_seen_at)}
        </span>
      </div>

      <div className="mt-5 flex-1">
        {role.two_sentence_summary ? (
          <p className="text-sm leading-6 text-zinc-300 [overflow-wrap:anywhere]">{role.two_sentence_summary}</p>
        ) : (
          <p className="text-sm leading-6 text-zinc-500 [overflow-wrap:anywhere]">A role summary will appear when details are available.</p>
        )}

        {roleRequirements.length > 0 && (
          <ul className="mt-4 space-y-2">
            {roleRequirements.map((requirement) => (
              <li key={requirement} className="flex gap-2.5 text-xs leading-5 text-zinc-400">
                <Check size={14} className="mt-0.5 shrink-0 text-emerald-500" />
                <span className="min-w-0 [overflow-wrap:anywhere]">{requirement}</span>
              </li>
            ))}
          </ul>
        )}

        {missingSkills.length > 0 && (
          <div className="mt-4">
            <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-amber-300/80">
              <Sparkles size={12} />
              Skill gaps
            </div>
            <div className="flex flex-wrap gap-1.5">
              {missingSkills.slice(0, 8).map((skill) => (
                <span key={skill} className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-[10px] text-amber-300">
                  {skill}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      <footer className="mt-5 flex min-w-0 flex-col items-stretch gap-3 border-t border-zinc-800/80 pt-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <div className="flex w-full min-w-0 flex-wrap gap-1.5 sm:w-auto">
          {feedbackOptions.map(({ action, label }) => {
            const active = selectedFeedback === action;
            return (
              <button
                key={action}
                type="button"
                disabled={feedbackPending}
                onClick={() => onFeedback?.(role, action)}
                className={`max-w-full whitespace-normal break-words rounded-lg px-2.5 py-2 text-left text-[11px] font-semibold transition disabled:cursor-wait disabled:opacity-50 ${
                  active
                    ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30"
                    : "text-zinc-500 hover:bg-zinc-800/80 hover:text-zinc-200"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>
        <a
          href={role.apply_url || undefined}
          target="_blank"
          rel="noreferrer"
          aria-disabled={!role.apply_url}
          className={`inline-flex w-full min-w-0 max-w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-center text-xs font-bold transition [overflow-wrap:anywhere] sm:w-auto ${
            role.apply_url
              ? "bg-emerald-400 text-zinc-950 shadow-glow hover:bg-emerald-300"
              : "pointer-events-none bg-zinc-800 text-zinc-500"
          }`}
        >
          Apply direct
          <ArrowUpRight size={14} />
        </a>
      </footer>
    </article>
  );
}
