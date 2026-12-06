import json
import math
import re
from functools import lru_cache
from typing import Iterable


SKILLS_60 = [
    "React","Go","Docker","Kubernetes","Swift","AWS","PyTorch","TypeScript","JavaScript","Python",
    "Java","C++","C#",".NET","Rust","Ruby","PHP","SQL","PostgreSQL","MongoDB","Redis","Kafka",
    "Spark","Hadoop","TensorFlow","Scikit-learn","Pandas","NumPy","Node.js","Django","Flask","FastAPI",
    "Spring","Android","Kotlin","Flutter","Vue","Angular","Terraform","Ansible","Linux","Git",
    "CI/CD","GraphQL","REST","Microservices","GCP","Azure","Snowflake","Airflow","Elasticsearch",
    "Jenkins","Prometheus","Grafana","OpenTelemetry","Nginx","Webpack","Next.js","Selenium","JUnit",
    "DynamoDB","Cassandra","S3","Lambda","Figma","Unity","Unreal",
]


@lru_cache(maxsize=1)
def _load_embedder():
    from sentence_transformers import SentenceTransformer

    from .config import Settings

    return SentenceTransformer(Settings().embedding_model)


@lru_cache(maxsize=1)
def _load_cross_encoder():
    from sentence_transformers import CrossEncoder

    from .config import Settings

    return CrossEncoder(Settings().cross_encoder_model)


def embed(text: str | list[str]) -> list[float] | list[list[float]]:
    result = _load_embedder().encode(text)
    if isinstance(text, str):
        return result.tolist()
    return [vector.tolist() for vector in result]


def rerank(query: str, candidates: list[str]) -> list[tuple[str, float]]:
    if not candidates:
        return []
    pairs = [(query, candidate) for candidate in candidates]
    scores = _load_cross_encoder().predict(pairs)
    return sorted(zip(candidates, (float(score) for score in scores)), key=lambda item: item[1], reverse=True)


def cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0


def extract_skills(text: str) -> set[str]:
    found: set[str] = set()
    for skill in SKILLS_60:
        escaped = re.escape(skill)
        if re.search(rf"(?<![\w]){escaped}(?![\w])", text, re.I if skill.isalpha() else 0):
            found.add(skill)
    return found


def skill_gap(job_text: str, resume_skills: Iterable[str]) -> dict:
    required = extract_skills(job_text)
    owned = {skill.lower() for skill in resume_skills}
    missing = sorted(skill for skill in required if skill.lower() not in owned)
    overlap = len(required.intersection({skill.lower() for skill in required if skill.lower() in owned}))
    overlap_ratio = overlap / len(required) if required else 1.0
    return {"overlap": overlap_ratio, "missing": missing, "required": sorted(required)}


def title_match(title: str, preferences: Iterable[str]) -> float:
    title_words = set(re.findall(r"[a-z0-9]+", title.lower()))
    preference_words = set(word for preference in preferences for word in re.findall(r"[a-z0-9]+", preference.lower()))
    return len(title_words & preference_words) / max(len(preference_words), 1)


def heuristic_score(job: dict, user: dict) -> float:
    resume_skills = extract_skills(json.dumps(user, ensure_ascii=False, default=str))
    gap = skill_gap(job.get("description_text", "") or job.get("title", ""), resume_skills)
    overlap = gap["overlap"]
    match = title_match(job.get("title", ""), user.get("track_preferences", []))
    return round(0.6 * overlap + 0.4 * match, 4)


def rank_candidates(jobs: list[dict], user: dict) -> list[dict]:
    ranked = []
    for job in jobs:
        score = heuristic_score(job, user)
        result = dict(job)
        result["match_score"] = score
        result["skill_gap"] = skill_gap(
            job.get("description_text", "") or job.get("title", ""),
            extract_skills(json.dumps(user, ensure_ascii=False, default=str)),
        )
        ranked.append(result)
    return sorted(ranked, key=lambda item: item["match_score"], reverse=True)[:20]
