"""2D plan PNG of a variant (furniture, clearances, changes vs current). STUB — to be implemented."""

from __future__ import annotations

from pathlib import Path

from tirol.design.apply import VARIANTS_DERIVED, AppliedVariant
from tirol.design.checks import Report


def render_variant_plan(av: AppliedVariant, report: Report | None = None, out: Path | None = None) -> Path:
    out = out or VARIANTS_DERIVED / av.name / "plan.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    from tirol.render import render

    render(av.plan, out=out, title=av.variant.title)
    return out
