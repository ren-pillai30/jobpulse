import { useEffect, useMemo, useState } from "react";
import { Bell, Check, Clock3, Globe2, LoaderCircle, Plus, Send, ShieldCheck, Trash2, X } from "lucide-react";
import { fetchProfile, saveProfile, sendTestPing } from "../api/client";
import type { UserProfile } from "../types";

interface SettingsModalProps {
  userId: string;
  onClose: () => void;
  onSaved: (profile: UserProfile) => void;
}

const tracks: [string, string][] = [
  ["swe", "SWE"], ["backend", "Backend"], ["frontend", "Frontend"], ["fullstack", "Fullstack"],
  ["ml", "AI / ML"], ["data", "Data"], ["devops_sre", "DevOps"], ["security", "Security"],
];
const levels: [string, string][] = [
  ["intern_summer", "Summer intern"], ["intern_6m_ppo", "6M + PPO"], ["new_grad", "New grad"],
  ["junior", "Junior"],
];
const locations = ["Bengaluru", "Chennai", "Hyderabad", "Pune", "Delhi NCR", "Remote India"];

function defaultProfile(id: string): UserProfile {
  return {
    id,
    track_preferences: ["swe"],
    level_preferences: ["intern_summer", "new_grad"],
    target_locations: ["Bengaluru", "Remote India"],
    max_experience_years: 2,
    excluded_keywords: [],
    custom_career_urls: [],
    daily_alert_cap: 15,
    email_notifications_enabled: true,
    discord_notifications_enabled: true,
  };
}

function hourValue(hour: number | null | undefined): string {
  return hour === null || hour === undefined ? "" : `${String(hour).padStart(2, "0")}:00`;
}

function validateWebhookFormat(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:"
      && ["discord.com", "discordapp.com"].includes(url.hostname)
      && url.pathname.startsWith("/api/webhooks/")
      && !url.username
      && !url.password
      && (!url.port || url.port === "443");
  } catch {
    return false;
  }
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: () => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={onChange}
      className={`relative h-6 w-11 rounded-full border transition ${checked ? "border-emerald-400/50 bg-emerald-500/30" : "border-zinc-700 bg-zinc-800"}`}
    >
      <span className={`absolute top-0.5 h-4 w-4 rounded-full transition ${checked ? "left-[22px] bg-emerald-300" : "left-0.5 bg-zinc-400"}`} />
    </button>
  );
}

function PillPicker({
  values,
  selected,
  onChange,
}: {
  values: [string, string][];
  selected: string[];
  onChange: (value: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {values.map(([value, label]) => {
        const active = selected.includes(value);
        return (
          <button
            key={value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(value)}
            className={`max-w-full whitespace-normal break-words rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${
              active
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-zinc-800 bg-zinc-950 text-zinc-500 hover:border-zinc-700 hover:text-zinc-200"
            }`}
          >
            {active && <Check size={12} className="mr-1 inline" />}
            {label}
          </button>
        );
      })}
    </div>
  );
}

export function SettingsModal({ userId, onClose, onSaved }: SettingsModalProps) {
  const [profile, setProfile] = useState<UserProfile>(() => defaultProfile(userId));
  const [newCareerUrl, setNewCareerUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    fetchProfile(userId)
      .then(setProfile)
      .catch(() => undefined);
  }, [userId]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [busy, onClose]);

  const webhookValid = useMemo(
    () => Boolean(profile.discord_webhook_url && validateWebhookFormat(profile.discord_webhook_url)),
    [profile.discord_webhook_url],
  );

  function update<K extends keyof UserProfile>(key: K, value: UserProfile[K]) {
    setProfile((current) => ({ ...current, [key]: value }));
  }

  function toggleList(key: "track_preferences" | "level_preferences" | "target_locations", value: string) {
    const current = profile[key];
    update(key, current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  }

  function addCareerUrl() {
    const value = newCareerUrl.trim();
    if (!value) return;
    try {
      const url = new URL(value);
      if (url.protocol !== "https:" && url.protocol !== "http:") throw new Error();
    } catch {
      setError("Enter a valid http or https careers URL.");
      return;
    }
    if (profile.custom_career_urls.length >= 5) {
      setError("You can add up to five custom career URLs.");
      return;
    }
    update("custom_career_urls", [...profile.custom_career_urls, value]);
    setNewCareerUrl("");
    setError("");
  }

  async function persistProfile(): Promise<UserProfile> {
    const saved = await saveProfile({ ...profile, id: userId });
    setProfile(saved);
    onSaved(saved);
    return saved;
  }

  async function saveChanges() {
    setBusy(true);
    setError("");
    setToast("");
    try {
      await persistProfile();
      setToast("Preferences saved.");
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save preferences.");
    } finally {
      setBusy(false);
    }
  }

  async function testDiscord() {
    setBusy(true);
    setError("");
    setToast("");
    try {
      await persistProfile();
      await sendTestPing(userId, "discord");
      setToast("Test ping sent to Discord.");
    } catch (testError) {
      setError(testError instanceof Error ? testError.message : "Unable to send test ping.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/75 p-2 backdrop-blur-sm sm:p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <section role="dialog" aria-modal="true" aria-labelledby="settings-title" className="modal-scrollbar my-auto max-h-[92vh] w-full min-w-0 max-w-3xl overflow-y-auto rounded-3xl border border-zinc-800 bg-[#111114] shadow-2xl shadow-black/60">
        <header className="sticky top-0 z-10 flex flex-wrap items-start justify-between gap-3 border-b border-zinc-800 bg-[#111114]/95 px-4 py-4 backdrop-blur-md sm:px-8 sm:py-5">
          <div className="min-w-0 flex-1">
            <div className="mb-2 inline-flex max-w-full flex-wrap items-center gap-2 rounded-full border border-cyan-500/20 bg-cyan-500/10 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.16em] text-cyan-300 [overflow-wrap:anywhere]">
              <Bell size={12} />
              Control room
            </div>
            <h2 id="settings-title" className="break-words text-xl font-bold tracking-tight text-white">Preferences &amp; alerts</h2>
            <p className="mt-1 text-sm text-zinc-500 [overflow-wrap:anywhere]">Tune the signal and choose where it lands.</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close settings" className="shrink-0 rounded-xl p-2 text-zinc-500 transition hover:bg-zinc-800 hover:text-white">
            <X size={18} />
          </button>
        </header>

        <div className="min-w-0 space-y-7 px-4 py-5 sm:px-8 sm:py-6">
          <section>
            <h3 className="mb-3 text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Role tracks</h3>
            <PillPicker values={tracks} selected={profile.track_preferences} onChange={(value) => toggleList("track_preferences", value)} />
          </section>

          <section>
            <h3 className="mb-3 text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Career stage</h3>
            <PillPicker values={levels} selected={profile.level_preferences} onChange={(value) => toggleList("level_preferences", value)} />
          </section>

          <section>
            <h3 className="mb-3 text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Target locations</h3>
            <PillPicker values={locations.map((location): [string, string] => [location, location])} selected={profile.target_locations} onChange={(value) => toggleList("target_locations", value)} />
          </section>

          <section className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="mb-2 block text-xs font-semibold text-zinc-400">Maximum experience (years)</span>
              <input
                type="number"
                min={0}
                max={50}
                value={profile.max_experience_years}
                onChange={(event) => update("max_experience_years", Number(event.target.value))}
                className="field-control"
              />
            </label>
            <label className="block">
              <span className="mb-2 block text-xs font-semibold text-zinc-400">Graduation year</span>
              <input
                type="number"
                min={2000}
                max={2100}
                value={profile.graduation_year ?? ""}
                onChange={(event) => update("graduation_year", event.target.value ? Number(event.target.value) : null)}
                placeholder="e.g. 2026"
                className="field-control"
              />
            </label>
          </section>

          <section>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Custom career URLs</h3>
                <p className="mt-1 text-[11px] text-zinc-600">Add up to five company boards to monitor.</p>
              </div>
              <span className="shrink-0 font-mono text-[10px] text-zinc-500">{profile.custom_career_urls.length}/5</span>
            </div>
            <div className="flex gap-2">
              <input value={newCareerUrl} onChange={(event) => setNewCareerUrl(event.target.value)} placeholder="https://careers.company.com" className="field-control min-w-0 flex-1" />
              <button type="button" onClick={addCareerUrl} disabled={profile.custom_career_urls.length >= 5} aria-label="Add career URL" className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-zinc-700 bg-zinc-900 text-zinc-300 transition hover:border-emerald-500/40 hover:text-emerald-300 disabled:opacity-40">
                <Plus size={16} />
              </button>
            </div>
            {profile.custom_career_urls.length > 0 && (
              <ul className="mt-3 space-y-2">
                {profile.custom_career_urls.map((url, index) => (
                  <li key={`${url}-${index}`} className="flex items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2.5">
                    <span className="truncate font-mono text-[11px] text-zinc-400">{url}</span>
                    <button type="button" aria-label={`Remove ${url}`} onClick={() => update("custom_career_urls", profile.custom_career_urls.filter((_, itemIndex) => itemIndex !== index))} className="shrink-0 rounded-lg p-1.5 text-zinc-600 transition hover:bg-rose-500/10 hover:text-rose-300">
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-2xl border border-zinc-800 bg-zinc-950/60 p-4 sm:p-5">
            <div className="mb-4 flex items-center gap-2">
              <Clock3 size={15} className="text-cyan-300" />
              <div>
                <h3 className="text-sm font-bold text-zinc-200">Quiet hours</h3>
                <p className="text-[11px] text-zinc-600">Times are stored in UTC.</p>
              </div>
            </div>
            <div className="grid min-w-0 gap-3 sm:grid-cols-2">
              <label className="min-w-0 text-xs text-zinc-500">Start
                <input type="time" value={hourValue(profile.quiet_hours_start)} onChange={(event) => update("quiet_hours_start", event.target.value ? Number(event.target.value.slice(0, 2)) : null)} className="field-control mt-2 px-2 sm:px-3.5" />
              </label>
              <label className="min-w-0 text-xs text-zinc-500">End
                <input type="time" value={hourValue(profile.quiet_hours_end)} onChange={(event) => update("quiet_hours_end", event.target.value ? Number(event.target.value.slice(0, 2)) : null)} className="field-control mt-2 px-2 sm:px-3.5" />
              </label>
            </div>
            <label className="mt-4 block max-w-xs text-xs text-zinc-500">Daily alert cap
              <input type="number" min={0} max={1000} value={profile.daily_alert_cap} onChange={(event) => update("daily_alert_cap", Number(event.target.value))} className="field-control mt-2" />
            </label>
          </section>

          <section>
            <h3 className="mb-3 text-xs font-bold uppercase tracking-[0.16em] text-zinc-300">Delivery channels</h3>
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-800 bg-zinc-950/60 p-3 sm:p-4">
                <div className="flex w-full min-w-0 items-center gap-3 sm:w-auto sm:flex-1">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-500/10 text-indigo-300"><Send size={16} /></span>
                  <div className="min-w-0 [overflow-wrap:anywhere]"><p className="text-sm font-semibold text-zinc-200">Discord alerts</p><p className="text-[11px] text-zinc-600">Deliver new matches to a webhook</p></div>
                </div>
                <div className="shrink-0"><Toggle checked={Boolean(profile.discord_notifications_enabled)} label="Enable Discord alerts" onChange={() => update("discord_notifications_enabled", !profile.discord_notifications_enabled)} /></div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-800 bg-zinc-950/60 p-3 sm:p-4">
                <div className="flex w-full min-w-0 items-center gap-3 sm:w-auto sm:flex-1">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-cyan-500/10 text-cyan-300"><Globe2 size={16} /></span>
                  <div className="min-w-0 [overflow-wrap:anywhere]"><p className="text-sm font-semibold text-zinc-200">Email alerts</p><p className="text-[11px] text-zinc-600">Send role digests to your profile email</p></div>
                </div>
                <div className="shrink-0"><Toggle checked={Boolean(profile.email_notifications_enabled)} label="Enable email alerts" onChange={() => update("email_notifications_enabled", !profile.email_notifications_enabled)} /></div>
              </div>
            </div>
            <label className="mt-4 block">
              <span className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-zinc-400">
                Discord webhook URL
                <span className={`inline-flex items-center gap-1 text-[10px] ${webhookValid ? "text-emerald-300" : profile.discord_webhook_url ? "text-rose-300" : "text-zinc-600"}`}>
                  <ShieldCheck size={12} />
                  {webhookValid ? "Format valid" : profile.discord_webhook_url ? "Check URL format" : "Not configured"}
                </span>
              </span>
              <input
                type="password"
                autoComplete="new-password"
                value={profile.discord_webhook_url || ""}
                onChange={(event) => update("discord_webhook_url", event.target.value || null)}
                placeholder="https://discord.com/api/webhooks/…"
                className="field-control font-mono text-xs"
              />
            </label>
            <button type="button" onClick={() => void testDiscord()} disabled={!webhookValid || busy} className="mt-3 inline-flex max-w-full flex-wrap items-center gap-2 whitespace-normal rounded-xl border border-indigo-400/20 bg-indigo-500/10 px-3.5 py-2.5 text-xs font-semibold text-indigo-200 transition hover:border-indigo-300/40 hover:bg-indigo-500/15 disabled:cursor-not-allowed disabled:opacity-40">
              {busy ? <LoaderCircle size={14} className="animate-spin" /> : <Send size={14} />}
              Send test ping
            </button>
          </section>

          {error && <p role="alert" className="rounded-xl border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</p>}
          {toast && <p role="status" className="rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">{toast}</p>}

          <footer className="flex flex-col-reverse gap-3 border-t border-zinc-800 pt-5 sm:flex-row sm:justify-end">
            <button type="button" onClick={onClose} className="w-full max-w-full whitespace-normal rounded-xl border border-zinc-800 px-4 py-3 text-sm font-semibold text-zinc-400 transition hover:border-zinc-700 hover:text-white sm:w-auto">Cancel</button>
            <button type="button" onClick={() => void saveChanges()} disabled={busy} className="inline-flex w-full max-w-full flex-wrap items-center justify-center gap-2 whitespace-normal rounded-xl bg-emerald-400 px-5 py-3 text-center text-sm font-bold text-zinc-950 transition hover:bg-emerald-300 disabled:cursor-wait disabled:opacity-60 sm:w-auto">
              {busy ? <LoaderCircle size={16} className="animate-spin" /> : <Check size={16} />}
              Save preferences
            </button>
          </footer>
        </div>
      </section>
    </div>
  );
}
