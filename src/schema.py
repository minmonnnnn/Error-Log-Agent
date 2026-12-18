"""Pydantic models for incident records."""
from enum import Enum

from pydantic import BaseModel, Field


class Severity(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Confidence(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class ResolutionStatus(str, Enum):
    open = "open"
    resolved = "resolved"


class Incident(BaseModel):
    # id is assigned by the knowledge base when saving.
    id: str = ""
    timestamp: str = "unknown"  # ISO 8601 if found in the log, else "unknown"
    machine: str = "unknown"
    line: str = "unknown"
    error_code: str = "unknown"
    severity: Severity
    summary: str
    probable_cause: str
    suggested_fix: str
    actions_taken: str = ""
    resolution_status: ResolutionStatus = ResolutionStatus.open
    confidence: Confidence
    missing_info: list[str] = Field(default_factory=list)
    raw_log: str = ""

    @property
    def needs_review(self) -> bool:
        """True if a human should double-check this record."""
        return self.confidence == Confidence.low
