import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  BriefcaseBusiness,
  Check,
  ChevronDown,
  CircleHelp,
  FileUser,
  MapPin,
  Search,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { fetchJobs, submitFeedback } from "./api/client";
import { OnboardingModal } from "./components/OnboardingModal";
import { RoleCard } from "./components/RoleCard";
import { SettingsModal } from "./components/SettingsModal";
import type { FeedbackAction, Role, UserProfile } from "./types";
import { missingSkillsForRole } from "./utils/resume";

type QuickFilter = "all" | "internships" | "new_grad" | "remote";

const quickFilters: { id: QuickFilter; label: string }[] = [
  { id: "all", label: "All open" },
  { id: "internships", label: "Internships" },
  { id: "new_grad", label: "New grad" },
  { id: "remote", label: "Remote India" },
];

const trackFilters = [
  ["All", "All"], ["swe", "SWE"], ["backend", "Backend"], ["frontend", "Frontend"],
  ["fullstack", "Fullstack"], ["ml", "AI / ML"], ["data", "Data"], ["devops_sre", "DevOps"],
  ["miscellaneous", "Miscellaneous"],
];
const locationFilters = ["All", "All India", "Bengaluru", "Chennai", "Hyderabad", "Pune", "Delhi NCR", "Remote India"];

function getUserId(): string {
  const saved = localStorage.getItem("jobpulse-user-id");
  if (saved) return saved;
  const generated = typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : `jp-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  localStorage.setItem("jobpulse-user-id", generated);
  return generated;
}

function readResumeSkills(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem("jobpulse-resume-skills") || "[]");
    return Array.isArray(saved) ? saved.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

function EmptyState({
  onReset,
  onUpload,
}: {
  onReset: () => void;
  onUpload: () => void;
}) {
  return (
    <div className="col-span-full flex min-h-[360px] flex-col items-center justify-center rounded-3xl border border-dashed border-zinc-800 bg-[#111114]/70 px-6 py-12 text-center">
      <div className="grid h-14 w-14 place-items-center rounded-2xl border border-zinc-800 bg-zinc-900 text-emerald-300">
        <BriefcaseBusiness size={22} />
      </div>
      <h2 className="mt-5 text-lg font-bold text-zinc-100">No roles in this signal</h2>
      <p className="mt-2 max-w-md text-sm leading-6 text-zinc-500">
        Newly discovered boards are quietly baselined to prevent alert floods. Try widening your filters, or add a resume so we can surface the skills that fit.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <button type="button" onClick={onReset} className="rounded-xl border border-zinc-700 px-4 py-2.5 text-xs font-semibold text-zinc-300 transition hover:border-zinc-500 hover:text-white">
          Clear filters
        </button>
        <button type="button" onClick={onUpload} className="inline-flex items-center gap-2 rounded-xl bg-emerald-400 px-4 py-2.5 text-xs font-bold text-zinc-950 transition hover:bg-emerald-300">
          <FileUser size={14} />
          Add resume
        </button>
      </div>
    </div>
  );
}

function RoleSkeleton() {
  return (
    <div className="min-h-[350px] animate-pulse rounded-2xl border border-zinc-800 bg-[#111114] p-6">
      <div className="h-3 w-28 rounded bg-zinc-800" />
      <div className="mt-4 h-6 w-3/4 rounded bg-zinc-800" />
      <div className="mt-5 flex gap-2">
        <div className="h-7 w-24 rounded-lg bg-zinc-900" />
        <div className="h-7 w-20 rounded-lg bg-zinc-900" />
        <div className="h-7 w-24 rounded-lg bg-zinc-900" />
      </div>
      <div className="mt-8 h-3 w-full rounded bg-zinc-900" />
      <div className="mt-3 h-3 w-5/6 rounded bg-zinc-900" />
      <div className="mt-3 h-3 w-2/3 rounded bg-zinc-900" />
    </div>
  );
}

export default function App() {
  const [userId] = useState(getUserId);
  const [roles, setRoles] = useState<Role[]>([]);
  const [search, setSearch] = useState("");
  const [track, setTrack] = useState("All");
  const [location, setLocation] = useState("All");
  const [quickFilter, setQuickFilter] = useState<QuickFilter>("all");
  const [includeBaselined, setIncludeBaselined] = useState<boolean | undefined>(undefined);
  const [showingBaseline, setShowingBaseline] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [resumeSkills, setResumeSkills] = useState(readResumeSkills);
  const [feedback, setFeedback] = useState<Record<string, FeedbackAction>>({});
  const [pendingFeedback, setPendingFeedback] = useState<Record<string, boolean>>({});
  const [toast, setToast] = useState("");

  const activeLocation = location !== "All"
    ? location
    : quickFilter === "remote"
      ? "Remote India"
      : undefined;
  const activeLevel = quickFilter === "internships"
    ? "internships"
    : quickFilter === "new_grad"
      ? "new_grad"
      : undefined;

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setApiError("");
      fetchJobs({
        userId,
        search: search.trim() || undefined,
        track: track === "All" ? undefined : track,
        level: activeLevel,
        location: activeLocation,
        includeBaseline: includeBaselined,
      })
        .then((result) => {
          if (!active) return;
          setRoles(result.roles);
          setShowingBaseline(result.showing_baseline);
          setLoading(false);
        })
        .catch((error: unknown) => {
          if (!active) return;
          setApiError(error instanceof Error ? error.message : "Could not load roles.");
          setRoles([]);
          setShowingBaseline(false);
          setLoading(false);
        });
    }, search ? 180 : 0);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [activeLevel, activeLocation, includeBaselined, quickFilter, refreshKey, search, track, userId]);

  const configuredFilters = useMemo(
    () => Number(track !== "All")
      + Number(location !== "All")
      + Number(Boolean(search.trim()))
      + Number(quickFilter === "internships" || quickFilter === "new_grad"),
    [location, quickFilter, search, track],
  );

  const handleFeedback = useCallback(async (role: Role, action: FeedbackAction) => {
    setPendingFeedback((current) => ({ ...current, [role.id]: true }));
    setToast("");
    try {
      await submitFeedback(userId, role.id, action);
      setFeedback((current) => ({ ...current, [role.id]: action }));
      setToast(`Marked “${role.title}” as ${action.replace("_", " ")}.`);
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not save feedback.");
    } finally {
      setPendingFeedback((current) => ({ ...current, [role.id]: false }));
    }
  }, [userId]);

  const resetFilters = () => {
    setSearch("");
    setTrack("All");
    setLocation("All");
    setQuickFilter("all");
  };

  const selectQuickFilter = (filter: QuickFilter) => {
    if (filter === "all") {
      resetFilters();
      return;
    }
    if (filter === "remote") {
      setLocation("Remote India");
    } else if (quickFilter === "remote") {
      setLocation("All");
    }
    setQuickFilter(filter);
  };

  const selectLocation = (value: string) => {
    setLocation(value);
    if (quickFilter === "remote" && value !== "Remote India") {
      setQuickFilter("all");
    }
  };

  const handleProfileSaved = (_profile: UserProfile) => {
    setRefreshKey((current) => current + 1);
  };

  return (
    <div className="min-h-screen bg-obsidian text-zinc-100">
      <header className="sticky top-0 z-30 border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur-md">
        <div className="mx-auto flex min-h-[72px] max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-7 lg:flex-nowrap lg:px-10">
          <a href="/" className="flex shrink-0 items-center gap-3" aria-label="JobPulse home">
            <span className="relative grid h-9 w-9 place-items-center rounded-xl border border-emerald-500/25 bg-emerald-500/10 text-emerald-300 shadow-glow">
              <Activity size={18} strokeWidth={2.2} />
              <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-zinc-950 bg-emerald-400">
                <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400 opacity-60" />
              </span>
            </span>
            <span className="text-[17px] font-extrabold tracking-[-0.06em] text-white">Job<span className="text-emerald-300">Pulse</span></span>
          </a>

          <nav aria-label="Quick role filters" className="hidden items-center gap-1 rounded-xl border border-zinc-800/80 bg-zinc-950/70 p-1 xl:flex">
            {quickFilters.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => selectQuickFilter(item.id)}
                className={`rounded-lg px-3 py-2 text-[11px] font-semibold transition ${
                  quickFilter === item.id ? "bg-zinc-800 text-white" : "text-zinc-500 hover:text-zinc-200"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-3">
            <div className="hidden items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/70 px-3 py-2 sm:flex">
              <span className={`h-1.5 w-1.5 rounded-full ${apiError ? "bg-rose-400" : loading ? "animate-pulse bg-cyan-300" : "bg-emerald-400"}`} />
              <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-zinc-400">{apiError ? "Disconnected" : loading ? "Syncing" : "Feed live"}</span>
            </div>
            <span className="hidden rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 font-mono text-[11px] text-zinc-300 sm:inline-flex">
              {loading ? "—" : roles.length} <span className="ml-1.5 text-zinc-600">open</span>
            </span>
            <button type="button" onClick={() => setOnboardingOpen(true)} aria-label="Resume and profile" className="inline-flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2.5 text-[11px] font-semibold text-zinc-300 transition hover:border-zinc-700 hover:text-white">
              <FileUser size={14} className="text-cyan-300" />
              <span className="hidden sm:inline">Resume &amp; profile</span>
            </button>
            <button type="button" onClick={() => setSettingsOpen(true)} aria-label="Preferences and alerts" className="inline-flex items-center gap-2 rounded-xl bg-emerald-400 px-3 py-2.5 text-[11px] font-bold text-zinc-950 transition hover:bg-emerald-300 sm:px-3.5">
              <Settings2 size={15} />
              <span className="hidden sm:inline">Preferences</span>
            </button>
          </div>
        </div>
        <div className="border-t border-zinc-800/50 px-4 py-2 xl:hidden">
          <nav aria-label="Quick role filters" className="mx-auto flex max-w-[1440px] gap-1 overflow-x-auto">
            {quickFilters.map((item) => (
              <button key={item.id} type="button" onClick={() => selectQuickFilter(item.id)} className={`shrink-0 rounded-lg px-3 py-1.5 text-[10px] font-semibold ${quickFilter === item.id ? "bg-zinc-800 text-white" : "text-zinc-500"}`}>
                {item.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-4 pb-16 pt-6 sm:px-7 sm:pt-8 lg:px-10">
        <section className="scroll-mt-32 flex flex-col justify-between gap-5 lg:flex-row lg:items-end">
          <div>
            <p className="mb-2 flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-emerald-300/80">
              <span className="h-px w-5 bg-emerald-400/70" />
              Developer role intelligence
            </p>
            <h1 className="text-3xl font-extrabold tracking-[-0.055em] text-white sm:text-4xl">Find your next move.</h1>
            <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-500">A clean signal across internships and early-career engineering roles.</p>
          </div>
          <div className="grid w-full grid-cols-1 gap-3 sm:grid-cols-2 lg:w-auto">
            <div className="flex min-w-0 items-center gap-3 rounded-2xl border border-zinc-800 bg-[#111114] px-4 py-3">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-500/10 text-emerald-300"><BriefcaseBusiness size={17} /></span>
              <div>
                <div className="font-mono text-lg font-semibold leading-none text-white">{loading ? "—" : roles.length}</div>
                <div className="mt-1 text-[10px] text-zinc-500">roles in this view</div>
              </div>
            </div>
            <div className="flex min-w-0 items-center gap-3 rounded-2xl border border-zinc-800 bg-[#111114] px-4 py-3">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-cyan-500/10 text-cyan-300"><Sparkles size={17} /></span>
              <div>
                <div className="font-mono text-lg font-semibold leading-none text-white">{configuredFilters}</div>
                <div className="mt-1 text-[10px] text-zinc-500">active filters</div>
              </div>
            </div>
          </div>
        </section>

        <section className="mt-8 rounded-2xl border border-zinc-800 bg-[#111114]/90 p-4 sm:p-5">
          <div className="flex flex-col gap-5">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
              <label className="relative block flex-1">
                <Search size={16} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-zinc-600" />
                <input
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search companies, titles, or skills…"
                  className="h-12 w-full rounded-xl border border-zinc-800 bg-zinc-950 pl-11 pr-4 text-sm text-zinc-100 placeholder:text-zinc-600 transition focus:border-emerald-500/40 focus:outline-none"
                />
              </label>
              <div className="flex items-center gap-2 text-[10px] text-zinc-600">
                <SlidersHorizontal size={14} />
                Refine signal
                <ChevronDown size={13} className="lg:hidden" />
              </div>
            </div>

            <div className="flex flex-col gap-4 border-t border-zinc-800/70 pt-4">
              <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center">
                <span className="w-16 shrink-0 font-mono text-[9px] uppercase tracking-[0.18em] text-zinc-600">Track</span>
                <div className="min-w-0 flex flex-wrap gap-2">
                  {trackFilters.map(([value, label]) => (
                    <button key={value} type="button" onClick={() => setTrack(value)} aria-pressed={track === value} className={`rounded-lg border px-3 py-2 text-[10px] font-semibold transition ${
                      track === value ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "border-transparent text-zinc-500 hover:border-zinc-800 hover:bg-zinc-900 hover:text-zinc-200"
                    }`}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center">
                <span className="w-16 shrink-0 font-mono text-[9px] uppercase tracking-[0.18em] text-zinc-600">Location</span>
                <div className="min-w-0 flex flex-wrap gap-2">
                  {locationFilters.map((item) => {
                    const active = location === item;
                    return (
                      <button key={item} type="button" onClick={() => selectLocation(item)} aria-pressed={active} className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-[10px] font-semibold transition ${
                        active ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-200" : "border-transparent text-zinc-500 hover:border-zinc-800 hover:bg-zinc-900 hover:text-zinc-200"
                      }`}>
                        {item !== "All" && <MapPin size={11} />}
                        {item}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="mt-8">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold tracking-tight text-zinc-100">Open opportunities</h2>
              <p className="mt-1 text-xs text-zinc-600">{quickFilters.find((item) => item.id === quickFilter)?.label} · refreshed from monitored sources</p>
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <button
                type="button"
                role="switch"
                aria-checked={showingBaseline}
                onClick={() => setIncludeBaselined(!showingBaseline)}
                className="inline-flex items-center gap-2 text-[11px] font-medium text-zinc-400 transition hover:text-zinc-200"
              >
                <span>Show baselined roles</span>
                <span className={`relative h-5 w-9 rounded-full border transition ${showingBaseline ? "border-amber-400/50 bg-amber-500/30" : "border-zinc-700 bg-zinc-800"}`}>
                  <span className={`absolute top-0.5 h-3.5 w-3.5 rounded-full transition ${showingBaseline ? "left-[18px] bg-amber-300" : "left-0.5 bg-zinc-400"}`} />
                </span>
              </button>
              {configuredFilters > 0 && (
                <button type="button" onClick={resetFilters} className="inline-flex items-center gap-1.5 text-[11px] font-medium text-zinc-500 transition hover:text-zinc-200">
                  <X size={13} />
                  Clear filters
                </button>
              )}
            </div>
          </div>

          {apiError && (
            <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-500/20 bg-rose-500/5 px-4 py-3 text-xs text-rose-300">
              <span>{apiError}</span>
              <button type="button" onClick={() => setRefreshKey((value) => value + 1)} className="font-semibold underline underline-offset-4">Retry</button>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {loading ? (
              Array.from({ length: 4 }, (_, index) => <RoleSkeleton key={index} />)
            ) : roles.length ? (
              roles.map((role) => (
                <RoleCard
                  key={role.id}
                  role={role}
                  missingSkills={resumeSkills.length ? missingSkillsForRole(role, resumeSkills) : []}
                  selectedFeedback={feedback[role.id]}
                  feedbackPending={pendingFeedback[role.id]}
                  onFeedback={handleFeedback}
                />
              ))
            ) : !apiError ? (
              <EmptyState onReset={resetFilters} onUpload={() => setOnboardingOpen(true)} />
            ) : null}
          </div>
        </section>

        <footer className="mt-12 flex flex-col items-center justify-between gap-3 border-t border-zinc-900 pt-5 text-[10px] text-zinc-600 sm:flex-row">
          <span className="font-mono">JOBPULSE / SIGNAL OVER NOISE</span>
          <span className="inline-flex items-center gap-1.5"><CircleHelp size={12} /> New boards are silently baselined before alerts begin.</span>
        </footer>
      </main>

      {toast && (
        <div role="status" className="fixed inset-x-4 bottom-4 z-40 flex max-w-sm items-center gap-3 rounded-2xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-xs text-zinc-200 shadow-xl sm:inset-x-auto sm:bottom-5 sm:right-5">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-emerald-500/10 text-emerald-300"><Check size={14} /></span>
          <span className="flex-1">{toast}</span>
          <button type="button" onClick={() => setToast("")} aria-label="Dismiss notification" className="text-zinc-600 hover:text-white"><X size={14} /></button>
        </div>
      )}

      {settingsOpen && <SettingsModal userId={userId} onClose={() => setSettingsOpen(false)} onSaved={handleProfileSaved} />}
      {onboardingOpen && (
        <OnboardingModal
          userId={userId}
          onClose={() => setOnboardingOpen(false)}
          onSaved={(skills) => {
            setResumeSkills(skills);
            setRefreshKey((current) => current + 1);
          }}
        />
      )}
    </div>
  );
}
