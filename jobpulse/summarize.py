import re
from typing import Optional

from .config import Settings
from .db import Database, utcnow


def regex_summary(description: str, title: str = "") -> tuple[str, list[str], str]:
    clean = re.sub(r"\s+", " ", description or "").strip()
    sentences = re.findall(r"[^.!?]+[.!?]?", clean)
    overview = " ".join(part.strip() for part in sentences[:2]).strip(" ")
    if not overview:
        overview = f"{title or 'The role'} offers responsibility across a focused engineering team."
    if len(re.findall(r"[^.!?]+[.!?]?", overview)) < 2:
        overview = f"{overview} Candidates should be eager to learn and deliver production-quality work."
    requirements = re.findall(r"\b(?:React|Go|Python|Java|JavaScript|TypeScript|SQL|AWS|Docker|Kubernetes|Git|C\+\+|Rust|TensorFlow|PyTorch)\b", clean, re.I)
    requirements = list(dict.fromkeys(requirements))[:5]
    if len(requirements) < 3:
        requirements += ["Strong problem-solving skills", "Clear communication", "Relevant project or internship experience"]
    return overview[:300], requirements[:5], "regex"


def summarize_job(db: Database, job: dict, settings: Optional[Settings] = None) -> dict:
    existing = db.fetchone("SELECT * FROM summaries WHERE job_id=?", (job["id"],))
    if existing:
        existing["key_requirements"] = __import__("json").loads(existing["key_requirements"] or "[]")
        return existing

    summary, requirements, generated_by = regex_summary(job.get("description_text", ""), job.get("title", ""))
    db.execute(
        """INSERT INTO summaries(job_id,two_sentence_summary,key_requirements,generated_by,created_at)
        VALUES(?,?,?,?,?)
        ON CONFLICT(job_id) DO UPDATE SET
        two_sentence_summary=excluded.two_sentence_summary,
        key_requirements=excluded.key_requirements,
        generated_by=excluded.generated_by,
        created_at=excluded.created_at""",
        (job["id"], summary, __import__("json").dumps(requirements), generated_by, utcnow()),
    )
    return {"job_id": job["id"], "two_sentence_summary": summary, "key_requirements": requirements, "generated_by": generated_by}
