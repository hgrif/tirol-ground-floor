"""Design checks for a variant (`uv run tirol check-variant <name>`).

    report = check_variant(apply_variant(load_variant("optie_1")))
    report.ok, report.findings, report.metrics, report.to_text()

Checks (each Finding has a `check` name, severity, ids and a plan point `where` for markers):

- geometry     plan validation of the changed plan (errors) + apply notes (info)
- items        items inside rooms, not in walls, not overlapping each other, fit under the ceiling
- clearances   clearance zones free of walls and hard item bodies (zones may overlap each other)
- walkways     free width of the main routes from the front door (>= 900 guidance, >= 800 minimum)
- door_swings  swept door leaves vs items, walls and other leaves
- kitchen      work triangle, counter length, landing/prep space, island distances
- sanitary     toilet room / bathroom minimum sizes and free zones (Bouwbesluit 2012 / Bbl, NEN 1814 / Woonkeur)
- soil_stack   drain distances to the soil stack in W_shaft, fall/drop, crawl-space note
- structure    removed / opened load-bearing walls, the W_rear_orig pier, items against load-bearing walls
- floor        underfloor-heating build-up: clear heights, thresholds, first stair riser

Thresholds are design guidance (see `tirol.design.library`), not a building permit check.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from tirol.design.apply import AppliedVariant
from tirol.design.checks_common import Ctx, Finding, Severity
from tirol.design.checks_rooms import (
    check_drains,
    check_floor,
    check_kitchen,
    check_sanitary,
    check_structure,
    room_metrics,
)
from tirol.design.checks_space import (
    check_clearances,
    check_door_swings,
    check_geometry,
    check_items,
    check_walkways,
)
from tirol.design.library import is_person

__all__ = ["CHECKS", "Finding", "Report", "Severity", "check_variant"]

CHECKS: dict[str, str] = {
    "geometry": "Geometry validity",
    "items": "Items in rooms",
    "clearances": "Clearance zones",
    "walkways": "Walkway widths",
    "door_swings": "Door swings",
    "kitchen": "Kitchen",
    "sanitary": "Sanitary",
    "soil_stack": "Drains and soil stack",
    "structure": "Structure",
    "floor": "Floor build-up / headroom",
}
_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class Report:
    variant: str
    findings: list[Finding] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)  # e.g. room areas, stack distances, triangle legs

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def count(self, severity: Severity) -> int:
        return sum(f.severity == severity for f in self.findings)

    def by_check(self, check: str) -> list[Finding]:
        return [f for f in self.findings if f.check == check]

    def to_text(self) -> str:
        m = self.metrics
        lines = [
            f"# check-variant {self.variant}: {'OK' if self.ok else 'ERRORS'}",
            "",
            f"**{self.count('error')} errors, {self.count('warning')} warnings, {self.count('info')} info**",
        ]
        checks = list(CHECKS) + sorted({f.check for f in self.findings} - set(CHECKS))
        for check in checks:
            fs = sorted(self.by_check(check), key=lambda f: _ORDER[f.severity])
            if not fs:
                continue
            lines += ["", f"## {CHECKS.get(check, check)}", ""]
            for f in fs:
                ids = f" `{', '.join(f.ids)}`" if f.ids else ""
                lines.append(f"- **{f.severity}**: {f.message}{ids}")

        lines += ["", "## Metrics", ""]
        if "total_room_area_m2" in m:
            zones = ", ".join(f"{z} {a:.1f}" for z, a in m.get("area_by_zone_m2", {}).items())
            lines.append(f"- Room area: {m['total_room_area_m2']:.1f} m2 ({zones})")
        if "counts" in m:
            lines.append("- Counts: " + ", ".join(f"{k} {v}" for k, v in m["counts"].items()))
        if "counter_length_mm" in m:
            lines.append(f"- Counter length: {m['counter_length_mm']} mm")
        if wt := m.get("work_triangle"):
            lines.append("- Work triangle: " + ", ".join(f"{k} {v} mm" for k, v in wt.items()))
        if routes := m.get("routes_mm"):
            lines += ["", "| Route from front door | Narrowest width (mm) |", "|---|---:|"]
            lines += [f"| {k} | {v:.0f} |" for k, v in routes.items()]
        if drains := m.get("drains"):
            lines += [
                "",
                f"Soil stack (W_shaft centre) at {tuple(m.get('soil_stack_point', []))}",
                "",
                "| Item | Type | Role | Straight (mm) | Orthogonal (mm) | Pipe | Drop 1:100-1:50 (mm) |",
                "|---|---|---|---:|---:|---:|---:|",
            ]
            lines += [
                f"| {d['id']} | {d['type']} | {d['role'] or ''} | {d['euclid_mm']} | {d['manhattan_mm']} | "
                f"{d['pipe_mm']} | {d['drop_mm_1_100']}-{d['drop_mm_1_50']} |"
                for d in drains
            ]
        if san := m.get("sanitary_rooms"):
            lines += [
                "",
                "| Sanitary room | Kind | Size (mm) | Area (m2) | Free circle (mm) |",
                "|---|---|---|---:|---:|",
            ]
            lines += [
                f"| {rid} | {s['kind']} | {s['w']} x {s['l']} | {s['area_m2']} | {s.get('turning_circle_mm', '')} |"
                for rid, s in san.items()
            ]
        if ch := m.get("clear_height_mm"):
            lines += ["", "- Clear height after floor build-up: " + ", ".join(f"{k} {v}" for k, v in ch.items())]
        return "\n".join(lines)


def check_variant(av: AppliedVariant) -> Report:
    # scale figures (people) are for the renders only: never obstacles, never furniture findings
    ctx = Ctx(replace(av, items=[it for it in av.items if not is_person(it.lib.key)]))
    report = Report(variant=av.name)
    m = report.metrics
    report.findings += check_geometry(ctx)
    report.findings += check_items(ctx)
    report.findings += check_clearances(ctx)
    report.findings += check_walkways(ctx, m)
    report.findings += check_door_swings(ctx)
    report.findings += check_kitchen(ctx, m)
    report.findings += check_sanitary(ctx, m)
    report.findings += check_drains(ctx, m)
    report.findings += check_structure(ctx)
    report.findings += check_floor(ctx, m)
    room_metrics(ctx, m)
    return report
