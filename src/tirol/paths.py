"""Where every generated file lives: the one place that knows the layout of ``derived/``.

    derived/
      current/                  the base model/plan.json, laid out like any option
      <variant>/                mirrors model/variants/<variant>.json
        geometry.json           exact-mm geometry for Blender / web / sketch pad (checked by CI)
        report.md               design checks (variants only)
        costs.md                cost range (`tirol cost`); all options side by side: _compare/costs.md
        lighting/               lighting & electrical plan (`tirol lighting`): lighting.png, lighting.dxf, report.md
        plan/                   2D, printable: plan.png, compare.png, plan.dxf, cad_plan.{pdf,png}, freecad_plan.svg
        model/                  3D files to open elsewhere: model.blend/.glb, model.FCStd/.step/.ifc, freecad_iso.svg
        pascal/                 scene.json for the Pascal Editor; pushed.json + pushed_scene.json, edited/ (--open/--pull), gitignored
        views/<style>/          rendered pictures; <style> = "neutral" (unstyled) or a model/styles/ profile
          top_ortho.png, birdseye.png, overview.png, eye/<camera>.png, angles/<view>.png, mood/<camera>*.png
        views/pascal/           pictures from the local Pascal editor at the same cameras (`tirol pascal --shots`):
          birdseye.png, eye_level.png, eye/<camera>.png, shots.json
        _work/                  intermediates (gitignored): passes/<style>/<camera>/{clay,depth,edges}.png, prompt.txt;
                                mood_attempts/<style>/<camera>_<n>.png (+ .check.json): every paid mood attempt
                                mood_edit/<style>/<camera>.jpg: area a masked mood edit may touch
      _compare/                 sheets comparing all options: <style>.png, <style>_mood.png; slot_<slot>_on_<variant>.png
      _mix/<_mix_name>/         throwaway mix-and-match variants (`tirol mix`): recipe.json, report.md, plan/ (gitignored)

Names starting with ``_`` and the name ``current`` are reserved; variants may not use them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "derived"
BASE_NAME = "current"
NEUTRAL_STYLE = "neutral"
PASCAL_SHOTS = "pascal"  # views/pascal/: pictures from the local Pascal editor, not a style profile
COMPARE_DIR = DERIVED / "_compare"


MIX_PREFIX = "_mix_"


def is_mix(name: str) -> bool:
    """A throwaway mix-and-match variant from `tirol mix` (lives in derived/_mix/<name>/, never in git)."""
    return name.startswith(MIX_PREFIX)


def is_reserved(name: str) -> bool:
    """True for names a variant may not take (they would clash with the base plan or a non-plan folder)."""
    return name == BASE_NAME or name.startswith("_")


@dataclass(frozen=True)
class PlanOutputs:
    """Output paths of one plan: the base plan (``current``) or a design variant."""

    name: str
    derived: Path = DERIVED

    @property
    def is_base(self) -> bool:
        return self.name == BASE_NAME

    @property
    def root(self) -> Path:
        return self.derived / self.name

    @property
    def geometry(self) -> Path:
        return self.root / "geometry.json"

    @property
    def report(self) -> Path:
        return self.root / "report.md"

    # cost range (`tirol cost`)
    @property
    def costs(self) -> Path:
        return self.root / "costs.md"

    # 2D
    @property
    def plan_dir(self) -> Path:
        return self.root / "plan"

    @property
    def plan_png(self) -> Path:
        return self.plan_dir / "plan.png"

    @property
    def compare_png(self) -> Path:
        return self.plan_dir / "compare.png"

    @property
    def dxf(self) -> Path:
        return self.plan_dir / "plan.dxf"

    # lighting & electrical plan (model/lighting/<variant>.json, `tirol lighting`)
    @property
    def lighting_dir(self) -> Path:
        return self.root / "lighting"

    @property
    def lighting_png(self) -> Path:
        return self.lighting_dir / "lighting.png"

    @property
    def lighting_dxf(self) -> Path:
        return self.lighting_dir / "lighting.dxf"

    @property
    def lighting_report(self) -> Path:
        return self.lighting_dir / "report.md"

    # 3D
    @property
    def model_dir(self) -> Path:
        return self.root / "model"

    MODEL_STEM = "model"

    def glb(self, style: str | None = None) -> Path:
        """Path to the exported GLB (``model.glb`` or ``model_<style>.glb``)."""
        suffix = f"_{style}" if style else ""
        return self.model_dir / f"{self.MODEL_STEM}{suffix}.glb"

    # Pascal Editor scene graph (docs/tools/pascal_editor.md)
    @property
    def pascal_dir(self) -> Path:
        return self.root / "pascal"

    @property
    def pascal_scene(self) -> Path:
        return self.pascal_dir / "scene.json"

    @property
    def pascal_push_state(self) -> Path:
        """Id + version of the scene last sent to the local editor (`tirol pascal --open`)."""
        return self.pascal_dir / "pushed.json"

    @property
    def pascal_pushed_scene(self) -> Path:
        """The graph last sent to the editor (`--open`), or the last one applied (`--pull --apply`): the baseline a
        pull is compared with (pascal_pull.py)."""
        return self.pascal_dir / "pushed_scene.json"

    @property
    def pascal_edited_dir(self) -> Path:
        """Graphs saved from the local editor before an overwrite, or with `--pull`."""
        return self.pascal_dir / "edited"

    # pictures
    @property
    def views_dir(self) -> Path:
        return self.root / "views"

    def view_dir(self, style: str | None = None) -> Path:
        return self.views_dir / (style or NEUTRAL_STYLE)

    @property
    def pascal_shots_dir(self) -> Path:
        """Pictures captured from the local Pascal editor at the Blender cameras (`tirol pascal <v> --shots`)."""
        return self.views_dir / PASCAL_SHOTS

    @property
    def pascal_shots_meta(self) -> Path:
        """Camera args, Pascal version, scene version and time of each `--shots` picture."""
        return self.pascal_shots_dir / "shots.json"

    # intermediates
    @property
    def work_dir(self) -> Path:
        return self.root / "_work"

    def passes_dir(self, style: str | None = None) -> Path:
        return self.work_dir / "passes" / (style or NEUTRAL_STYLE)

    def mood_attempts_dir(self, style: str | None = None) -> Path:
        return self.work_dir / "mood_attempts" / (style or NEUTRAL_STYLE)


def outputs(name: str | None = None, derived: Path = DERIVED) -> PlanOutputs:
    """Output paths for variant `name`, or for the base plan when `name` is None / ``current``.
    A `_mix_…` variant from `tirol mix` lives in derived/_mix/<name>/."""
    if name and is_mix(name):
        return PlanOutputs(name, derived / "_mix")
    return PlanOutputs(name or BASE_NAME, derived)


def compare_sheet(style: str, mood: bool = False, derived: Path = DERIVED) -> Path:
    """Cross-variant contact sheet for one style."""
    return derived / "_compare" / f"{style}{'_mood' if mood else ''}.png"


def trials_dir(name: str | None = None, derived: Path = DERIVED) -> Path:
    """Output directory for decor trials (``derived/_trials/`` or ``derived/_trials/<name>/``)."""
    base = derived / "_trials"
    return base / name if name else base


def plan_glb(name: str | None = None, style: str | None = None, derived: Path = DERIVED) -> Path:
    """Path to a plan's exported GLB (neutral ``model.glb`` or styled ``model_<style>.glb``)."""
    return outputs(name, derived=derived).glb(style)
