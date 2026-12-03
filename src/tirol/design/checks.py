"""Design checks for a variant (`uv run tirol check-variant <name>`). STUB — to be implemented."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from tirol.design.apply import AppliedVariant

Severity = Literal["error", "warning", "info"]


@dataclass
class Finding:
    check: str  # e.g. "items_in_rooms", "walkways", "door_swings", "kitchen", "sanitary", "soil_stack", ...
    severity: Severity
    message: str
    ids: list[str] = field(default_factory=list)  # item/wall/opening/room ids involved
    where: tuple[float, float] | None = None  # plan point (mm) for markers in the plan render


@dataclass
class Report:
    variant: str
    findings: list[Finding] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)  # e.g. room areas, stack distances, triangle legs

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def to_text(self) -> str:
        lines = [f"# check-variant {self.variant}: {'OK' if self.ok else 'ERRORS'}"]
        for f in self.findings:
            lines.append(f"- [{f.severity}] {f.check}: {f.message}")
        return "\n".join(lines)


def check_variant(av: AppliedVariant) -> Report:
    return Report(variant=av.name)
