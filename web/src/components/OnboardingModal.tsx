import { useEffect, useMemo, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { FileText, FileUp, LoaderCircle, Sparkles, X } from "lucide-react";
import { fetchProfile, saveProfile } from "../api/client";
import type { UserProfile } from "../types";
import { extractGraduationYear, extractSkills, inferTracks } from "../utils/resume";

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface OnboardingModalProps {
  userId: string;
  onClose: () => void;
  onSaved: (skills: string[]) => void;
}

function emptyProfile(id: string): UserProfile {
  return {
    id,
    track_preferences: [],
    level_preferences: [],
    target_locations: [],
    max_experience_years: 2,
    excluded_keywords: [],
    custom_career_urls: [],
    daily_alert_cap: 15,
    email_notifications_enabled: true,
    discord_notifications_enabled: true,
  };
}

export function OnboardingModal({ userId, onClose, onSaved }: OnboardingModalProps) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [tab, setTab] = useState<"upload" | "paste">("upload");
  const [resumeText, setResumeText] = useState("");
  const [fileName, setFileName] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [profile, setProfile] = useState<UserProfile>(() => emptyProfile(userId));

  const skills = useMemo(() => extractSkills(resumeText), [resumeText]);
  const graduationYear = useMemo(() => extractGraduationYear(resumeText), [resumeText]);

  useEffect(() => {
    fetchProfile(userId).then(setProfile).catch(() => undefined);
  }, [userId]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [busy, onClose]);

  async function readPdf(file: File) {
    setError("");
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setError("Choose a PDF file to extract your profile.");
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      setError("PDFs must be smaller than 12 MB.");
      return;
    }

    setBusy(true);
    setFileName(file.name);
    try {
      const document = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
      const pageCount = Math.min(document.numPages, 30);
      const pageTexts = await Promise.all(
        Array.from({ length: pageCount }, async (_, index) => {
          const page = await document.getPage(index + 1);
          const content = await page.getTextContent();
          return content.items.map((item) => ("str" in item ? item.str : "")).join(" ");
        }),
      );
      const extracted = pageTexts.join("\n").trim();
      if (!extracted) {
        setError("No selectable text found. Try the paste tab or a text-based PDF.");
        setFileName("");
        return;
      }
      setResumeText(extracted);
    } catch {
      setError("Could not read this PDF. Try another file or paste the resume text.");
      setFileName("");
    } finally {
      setBusy(false);
    }
  }

  async function saveResume() {
    if (!resumeText.trim()) {
      setError("Add a resume PDF or paste your resume text first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const inferredTracks = inferTracks(resumeText);
      await saveProfile({
        ...profile,
        id: userId,
        track_preferences: profile.track_preferences.length ? profile.track_preferences : inferredTracks,
        graduation_year: graduationYear ?? profile.graduation_year ?? null,
      });
      localStorage.setItem("jobpulse-resume-skills", JSON.stringify(skills));
      onSaved(skills);
      onClose();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Unable to save profile.");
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
      <section role="dialog" aria-modal="true" aria-labelledby="resume-title" className="modal-scrollbar my-auto max-h-[92vh] w-full min-w-0 max-w-2xl overflow-y-auto rounded-3xl border border-zinc-800 bg-[#111114] shadow-2xl shadow-black/60">
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-zinc-800 px-4 py-4 sm:px-8 sm:py-5">
          <div className="min-w-0 flex-1">
            <div className="mb-2 inline-flex max-w-full flex-wrap items-center gap-2 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.16em] text-emerald-300 [overflow-wrap:anywhere]">
              <Sparkles size={12} />
              Local resume parsing
            </div>
            <h2 id="resume-title" className="break-words text-xl font-bold tracking-tight text-white">Build your signal profile</h2>
            <p className="mt-1 text-sm text-zinc-500 [overflow-wrap:anywhere]">Your resume stays in this browser. Only extracted preferences are saved.</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close dialog" className="shrink-0 rounded-xl p-2 text-zinc-500 transition hover:bg-zinc-800 hover:text-white">
            <X size={18} />
          </button>
        </header>

        <div className="min-w-0 px-4 py-5 sm:px-8 sm:py-6">
          <div className="mb-5 flex w-full rounded-xl border border-zinc-800 bg-zinc-950 p-1 sm:w-fit">
            <button type="button" onClick={() => setTab("upload")} className={`min-w-0 flex-1 whitespace-normal rounded-lg px-2 py-2 text-xs font-semibold transition sm:flex-none sm:px-4 ${tab === "upload" ? "bg-zinc-800 text-white" : "text-zinc-500 hover:text-zinc-200"}`}>
              Upload PDF
            </button>
            <button type="button" onClick={() => setTab("paste")} className={`min-w-0 flex-1 whitespace-normal rounded-lg px-2 py-2 text-xs font-semibold transition sm:flex-none sm:px-4 ${tab === "paste" ? "bg-zinc-800 text-white" : "text-zinc-500 hover:text-zinc-200"}`}>
              Paste text
            </button>
          </div>

          {tab === "upload" ? (
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                const file = event.dataTransfer.files[0];
                if (file) void readPdf(file);
              }}
              className={`flex min-h-48 w-full min-w-0 flex-col items-center justify-center rounded-2xl border border-dashed px-4 text-center transition sm:px-6 ${
                dragging ? "border-emerald-400 bg-emerald-500/10" : "border-zinc-700 bg-zinc-950/60 hover:border-zinc-500 hover:bg-zinc-900/70"
              }`}
            >
              <input
                ref={fileInput}
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void readPdf(file);
                  event.target.value = "";
                }}
              />
              {busy ? <LoaderCircle size={25} className="animate-spin text-emerald-400" /> : <FileUp size={25} className="text-emerald-400" />}
              <span className="mt-3 text-sm font-semibold text-zinc-200 [overflow-wrap:anywhere]">{fileName || "Drop your resume PDF here"}</span>
              <span className="mt-1 text-xs text-zinc-500">or browse files · PDF up to 12 MB</span>
            </button>
          ) : (
            <div>
              <label htmlFor="resume-text" className="mb-2 block text-xs font-semibold text-zinc-300">Resume text</label>
              <textarea
                id="resume-text"
                value={resumeText}
                onChange={(event) => {
                  setResumeText(event.target.value);
                  setFileName("");
                }}
                rows={8}
                placeholder="Paste your experience, projects, and technical skills…"
                className="w-full resize-y rounded-2xl border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm leading-6 text-zinc-200 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>
          )}

          {resumeText && (
            <div className="mt-5 rounded-2xl border border-zinc-800 bg-zinc-950/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                  <FileText size={15} className="text-cyan-400" />
                  Profile preview
                </div>
                {graduationYear && <span className="max-w-full break-words rounded-lg border border-cyan-500/20 bg-cyan-500/10 px-2.5 py-1 font-mono text-[10px] text-cyan-300">Class of {graduationYear}</span>}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {skills.length ? skills.slice(0, 14).map((skill) => (
                  <span key={skill} className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-[11px] text-zinc-300">{skill}</span>
                )) : <span className="text-xs text-zinc-500">No known technologies detected yet.</span>}
              </div>
              {skills.length > 14 && <p className="mt-2 text-[10px] text-zinc-600">and {skills.length - 14} more skills</p>}
            </div>
          )}

          {error && <p role="alert" className="mt-4 rounded-xl border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</p>}

          <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <button type="button" onClick={onClose} disabled={busy} className="w-full max-w-full whitespace-normal rounded-xl border border-zinc-800 px-4 py-3 text-sm font-semibold text-zinc-400 transition hover:border-zinc-700 hover:text-white disabled:opacity-50 sm:w-auto">
              Cancel
            </button>
            <button type="button" onClick={() => void saveResume()} disabled={busy} className="inline-flex w-full max-w-full flex-wrap items-center justify-center gap-2 whitespace-normal rounded-xl bg-emerald-400 px-5 py-3 text-center text-sm font-bold text-zinc-950 transition hover:bg-emerald-300 disabled:cursor-wait disabled:opacity-60 sm:w-auto">
              {busy ? <LoaderCircle size={16} className="animate-spin" /> : <Sparkles size={16} />}
              Save &amp; Compute Profile
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
