import type { Role } from "../types";

const skillNames = [
  "TypeScript", "JavaScript", "Python", "Java", "C++", "C#", "Go", "Rust", "Ruby", "Kotlin",
  "Swift", "React", "Next.js", "Vue", "Angular", "Node.js", "Django", "Flask", "FastAPI",
  "Spring", "SQL", "PostgreSQL", "MongoDB", "Redis", "Kafka", "Docker", "Kubernetes",
  "Terraform", "AWS", "GCP", "Azure", "PyTorch", "TensorFlow", "Pandas", "NumPy",
  "Scikit-learn", "Spark", "Airflow", "GraphQL", "REST", "Linux", "Git", "CI/CD",
];

function escapeRegex(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function extractSkills(text: string): string[] {
  return skillNames.filter((skill) => {
    const pattern = new RegExp(`(^|[^\\w])${escapeRegex(skill)}($|[^\\w])`, "i");
    return pattern.test(text);
  });
}

export function extractGraduationYear(text: string): number | null {
  const match = text.match(/\b(?:class of|graduat(?:e|ing|ion)(?: in)?|batch of)\s*(20\d{2})\b/i)
    || text.match(/\b(20\d{2})\s*(?:graduate|graduation|batch)\b/i);
  return match ? Number(match[1]) : null;
}

export function inferTracks(text: string): string[] {
  const lower = text.toLowerCase();
  const tracks = new Set<string>();
  if (/\b(frontend|front-end|react|vue|angular)\b/.test(lower)) tracks.add("frontend");
  if (/\b(backend|back-end|api|distributed systems)\b/.test(lower)) tracks.add("backend");
  if (/\b(fullstack|full-stack)\b/.test(lower)) tracks.add("fullstack");
  if (/\b(machine learning|artificial intelligence|pytorch|tensorflow|ml engineer)\b/.test(lower)) tracks.add("ml");
  if (/\b(data engineer|analytics|spark|airflow)\b/.test(lower)) tracks.add("data");
  if (/\b(devops|sre|kubernetes|terraform|infrastructure)\b/.test(lower)) tracks.add("devops_sre");
  if (/\b(software engineer|software developer|computer science)\b/.test(lower) || !tracks.size) tracks.add("swe");
  return [...tracks];
}

export function missingSkillsForRole(role: Role, resumeSkills: string[]): string[] {
  const description = [
    role.description_text || "",
    role.two_sentence_summary || "",
    Array.isArray(role.key_requirements) ? role.key_requirements.join(" ") : role.key_requirements || "",
  ].join(" ");
  const owned = new Set(resumeSkills.map((skill) => skill.toLowerCase()));
  return extractSkills(description).filter((skill) => !owned.has(skill.toLowerCase()));
}
