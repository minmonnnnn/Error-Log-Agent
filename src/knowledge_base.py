"""Knowledge base: save, load, search and find similar incidents (JSON file)."""
import json
import re
from pathlib import Path

from src.schema import Incident

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "incidents.json"

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "is", "was",
    "for", "with", "by", "it", "its", "that", "this", "as", "from", "be",
    "are", "not", "no", "so", "than", "then", "has", "had", "have",
}


def load_incidents(path: Path = DB_PATH) -> list[Incident]:
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Incident.model_validate(item) for item in data]


def _write(incidents: list[Incident], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [i.model_dump(mode="json") for i in incidents]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _next_id(incidents: list[Incident]) -> str:
    numbers = [int(m.group(1)) for i in incidents if (m := re.fullmatch(r"INC-(\d+)", i.id))]
    return f"INC-{max(numbers, default=0) + 1:04d}"


def save_incident(incident: Incident, path: Path = DB_PATH) -> Incident:
    """Assign an id, append the record to the file and return the saved copy."""
    incidents = load_incidents(path)
    saved = incident.model_copy(update={"id": _next_id(incidents)})
    incidents.append(saved)
    _write(incidents, path)
    return saved


def search_incidents(
    query: str = "",
    severity: str | None = None,
    machine: str | None = None,
    path: Path = DB_PATH,
) -> list[Incident]:
    """Keyword search (all words must match) plus optional severity/machine filters."""
    words = query.lower().split()
    results = []
    for inc in load_incidents(path):
        if severity and inc.severity.value != severity.lower():
            continue
        if machine and inc.machine.lower() != machine.lower():
            continue
        text = " ".join([
            inc.id, inc.machine, inc.line, inc.error_code, inc.summary,
            inc.probable_cause, inc.suggested_fix, inc.actions_taken, inc.raw_log,
        ]).lower()
        if all(w in text for w in words):
            results.append(inc)
    return results


def _keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in _STOPWORDS}


def find_similar(
    incident: Incident, limit: int = 3, path: Path = DB_PATH, min_score: int = 5
) -> list[tuple[Incident, int]]:
    """Return up to `limit` (past incident, score) pairs, best first.

    Only matches scoring at least `min_score` are returned, so by default a
    shared error code or machine is needed (keyword overlap alone is too noisy).

    Score: same known error code = 10, same known machine = 5,
    plus 1 per shared keyword in summary/probable cause.
    """
    mine = _keywords(incident.summary + " " + incident.probable_cause)
    scored = []
    for past in load_incidents(path):
        if incident.id and past.id == incident.id:
            continue
        score = 0
        if incident.error_code != "unknown" and past.error_code == incident.error_code:
            score += 10
        if incident.machine != "unknown" and past.machine.lower() == incident.machine.lower():
            score += 5
        score += len(mine & _keywords(past.summary + " " + past.probable_cause))
        if score >= min_score:
            scored.append((past, score))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:limit]
