import re


TRACK_PATTERNS = {
    "swe": r"\bsoftware|engineer|engineering\b",
    "backend": r"\bback[- ]?end|server|api|distributed systems\b",
    "frontend": r"\bfront[- ]?end|react|vue|angular|ui\b",
    "fullstack": r"\bfull[- ]?stack\b",
    "ml": r"\bmachine learning|ml|ai|pytorch|tensorflow\b",
    "data": r"\bdata engineer|data analyst|analytics|sql\b",
    "devops_sre": r"\bdevops|sre|infrastructure|kubernetes|terraform\b",
    "security": r"\bsecurity|cybersecurity|infosec\b",
    "mobile": r"\bandroid|ios|swift|kotlin|mobile\b",
}


def detect_track(text: str) -> str:
    lower = text.lower()
    for track, pattern in TRACK_PATTERNS.items():
        if re.search(pattern, lower):
            return track
    return "swe"


def detect_level(text: str) -> str:
    lower = text.lower()
    if re.search(r"\bintern|internship|trainee\b", lower):
        if re.search(r"\b6[- ]month|6m|ppo\b", lower):
            return "intern_6m_ppo"
        return "intern_summer"
    if re.search(r"\b(new grad|new graduate|graduate engineer|fresher)\b", lower):
        return "new_grad"
    if re.search(r"\b(senior|staff|principal)\b", lower):
        return "senior"
    if re.search(r"\b(junior|entry level|0[- ]?1|1[- ]?2)\b", lower):
        return "junior"
    return "mid"


def extract_batch_years(text: str) -> list[int]:
    return sorted(set(int(value) for value in re.findall(r"\b20[2-4]\d\b", text)))


def extract_min_experience(text: str) -> int:
    expression = re.compile(r"(\d+)\s*(?:-|to|\+)?\s*(\d+)?\s*(?:years?|yrs?)", re.I)
    values: list[int] = []
    for match in expression.finditer(text):
        values.append(int(match.group(1)))
    return min(values) if values else 0


def extract_stipend_ctc(text: str) -> str:
    matches = re.findall(r"(?:₹|rs\.?\s*|inr\s*)?\d+(?:\.\d+)?\s*(?:lpa|lakhs?|k/pm|per month)", text, re.I)
    return ", ".join(matches) if matches else ""

