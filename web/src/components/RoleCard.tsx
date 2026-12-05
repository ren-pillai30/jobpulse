import type { Role } from "../types";

export function RoleCard({ role }: { role: Role }) {
  return (
    <article>
      <h2>{role.title}</h2>
      <p>{role.company}</p>
      <p>{role.location_raw || "Location unspecified"}</p>
      <a href={role.apply_url} target="_blank" rel="noreferrer">Apply</a>
      <div>
        <button>Relevant</button>
        <button>Not Relevant</button>
        <button>Applied</button>
      </div>
    </article>
  );
}
