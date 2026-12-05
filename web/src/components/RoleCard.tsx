import type { Role } from "../types";

export function RoleCard({ role }: { role: Role }) {
  return (
    <article>
      <h2>{role.title}</h2>
      <p>{role.company}</p>
      <p>{role.location_raw || "Location unspecified"}</p>
      {role.two_sentence_summary && <p>{role.two_sentence_summary}</p>}
      {Array.isArray(role.key_requirements) && (
        <ul>{role.key_requirements.map((requirement) => <li key={requirement}>{requirement}</li>)}</ul>
      )}
      <a href={role.apply_url} target="_blank" rel="noreferrer">Apply</a>
      <div>
        <button>Relevant</button>
        <button>Not Relevant</button>
        <button>Applied</button>
      </div>
    </article>
  );
}
