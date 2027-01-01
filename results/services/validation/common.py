"""Common types shared by the validation pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

from results.services.parsers.common import ParsedFile


class Severity(str, Enum):
    AUTO = "auto"          # ≥ 0.92 — already applied, no user action needed
    SUGGEST = "suggest"    # 0.70 – 0.92 — user must approve
    BLOCK = "block"        # < 0.70 — user must resolve before import


@dataclass
class Issue:
    """A single problem the validator raised.

    `kind` is one of:
        "subject_name"   — raw subject name from workbook not in catalog
        "duplicate_student" — two rows in the same class look like the same person
        "range_check"    — score out of allowed bounds (rare — parser catches first)
    """
    kind: str
    severity: Severity
    raw_value: str
    suggested_value: str = ""
    confidence: float = 0.0
    sheet: str = ""
    row_index: int = -1       # index into ParsedRow.students (0-based)
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "severity": self.severity.value,
            "raw_value": self.raw_value,
            "suggested_value": self.suggested_value,
            "confidence": self.confidence,
            "sheet": self.sheet,
            "row_index": self.row_index,
            "detail": self.detail,
        }


@dataclass
class ValidationResult:
    """The orchestrator's output. The UI consumes this directly."""
    auto_fixes: List[Issue] = field(default_factory=list)
    suggestions: List[Issue] = field(default_factory=list)
    blocks: List[Issue] = field(default_factory=list)

    @property
    def has_blocks(self) -> bool:
        return any(self.blocks)

    @property
    def has_suggestions(self) -> bool:
        return any(self.suggestions)

    def to_dict(self) -> dict:
        return {
            "auto_fixes": [i.to_dict() for i in self.auto_fixes],
            "suggestions": [i.to_dict() for i in self.suggestions],
            "blocks": [i.to_dict() for i in self.blocks],
        }


# Subject name -> canonical name mapping after user decisions applied.
# The orchestrator builds this; the importer consumes it.
SubjectNameMap = Dict[str, str]
