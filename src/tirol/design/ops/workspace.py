"""In-memory workspace for editing a variant and its part files (`tirol.design.ops`)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import Point as ShpPoint

from tirol.design.apply import variant_path
from tirol.design.model import Part, Variant
from tirol.design.parts import TWEAKS, Composed, compose, dump_json, load_slots, part_path, recipes_using
from tirol.paths import is_mix
from tirol.plan import ROOT, Plan

_DEFAULT_ROOT = ROOT

KINDS = {
    "wall": ("walls_add", "walls_modify", "walls_remove"),
    "opening": ("openings_add", "openings_modify", "openings_remove"),
    "room": ("rooms_add", "rooms_modify", "rooms_remove"),
    "item": ("items", None, "items_remove"),
}
CATEGORY_SLOT = {"kitchen": "kitchen", "dining": "dining", "living": "living", "storage": "storage"}


class OpError(ValueError):
    pass


def _r(v: float) -> float:
    """Round to 0.1 mm and drop a trailing .0 (keeps the JSON short and stable)."""
    v = round(float(v), 1)
    return int(v) if v == int(v) else v


def _rel(p: Path, root: Path) -> Path:
    try:
        return p.relative_to(root)
    except ValueError:
        return p


def _ops_root() -> Path:
    """Resolve `ROOT` through `tirol.design.ops` so test monkeypatches on `ops.ROOT` take effect."""
    import tirol.design.ops as _ops

    return _ops.ROOT


def _ops_outputs(name: str | None = None):
    """Resolve `outputs` through `tirol.design.ops` so test monkeypatches on `ops.outputs` take effect."""
    import tirol.design.ops as _ops

    return _ops.outputs(name)


def _variant_path(name_or_path: str | Path, root: Path) -> Path:
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        return p
    if is_mix(p.stem):
        return _ops_outputs(p.stem).root / "recipe.json"
    if root != _DEFAULT_ROOT:
        return root / "model/variants" / f"{p.stem}.json"
    return variant_path(name_or_path)


@dataclass
class Workspace:
    """A variant plus every file it is made of, held in memory until `save()`."""

    variant: str
    root: Path = field(default_factory=_ops_root)
    recipe_path: Path = field(init=False)
    recipe: dict = field(init=False)
    parts: dict[str, dict] = field(default_factory=dict)  # "slot/part" -> raw part JSON
    dirty: set[str] = field(default_factory=set)  # labels: "slot/part", TWEAKS, or the variant name
    created: dict[str, Path] = field(default_factory=dict)  # new files (fork-part, fork)
    log: list[str] = field(default_factory=list)
    style_edits: list[tuple[Path, dict]] = field(default_factory=list)  # pending style JSON edits (`op paint --style`)
    fork_data: dict | None = None  # pending variant JSON (`op fork`)

    def __post_init__(self) -> None:
        if not self.variant:
            self.recipe_path = self.root
            self.recipe = {}
            return
        self.recipe_path = _variant_path(self.variant, self.root)
        if not self.recipe_path.exists():
            raise OpError(f"variant not found: {self.variant}")
        self.recipe = json.loads(self.recipe_path.read_text())
        for slot, part in self.recipe.get("parts", {}).items():
            self.parts[f"{slot}/{part}"] = json.loads(part_path(slot, part, self.root).read_text())

    def base_plan(self) -> Plan:
        return Plan.load(self.root / self.recipe.get("base", "model/plan.json"))

    @property
    def is_recipe(self) -> bool:
        return bool(self.recipe.get("parts"))

    def doc(self, label: str) -> dict:
        """The change lists of a file: a part, the recipe's tweaks, or a monolithic variant itself."""
        if label in self.parts:
            return self.parts[label]
        if label == TWEAKS:
            return self.recipe.setdefault("tweaks", {})
        if label == self.recipe["name"]:
            return self.recipe
        raise OpError(f"{self.variant} has no part {label!r} (parts: {', '.join(self.parts) or 'none'})")

    def touch(self, label: str) -> None:
        self.dirty.add(label)

    def path_of(self, label: str) -> Path:
        if label in self.parts:
            slot, part = label.split("/")
            return part_path(slot, part, self.root)
        return self.recipe_path

    def recipe_model(self) -> Variant:
        return Variant.model_validate(self.recipe)

    def loader(self, slot: str, part: str) -> Part:
        label = f"{slot}/{part}"
        if label in self.parts:
            return Part.model_validate(self.parts[label])
        return Part.model_validate_json(part_path(slot, part, self.root).read_text())

    def compose(self, recipe: Variant | None = None) -> Composed:
        return compose(recipe or self.recipe_model(), root=self.root, part_loader=self.loader)

    def owner(self, kind: str, node_id: str) -> str | None:
        """Label of the file that adds / modifies / removes this node, None for an untouched base node."""
        return self.compose().owner.get((kind, node_id))

    def default_label(self, part_slot: str | None = None) -> str:
        """Where a change to a base node goes: `--part <slot>` of the recipe, else the tweaks (or the variant)."""
        if not self.is_recipe:
            return self.recipe["name"]
        if part_slot:
            parts = self.recipe["parts"]
            if part_slot == TWEAKS:
                return TWEAKS
            if part_slot not in parts:
                raise OpError(f"--part {part_slot}: {self.variant} has no {part_slot} slot ({', '.join(parts)})")
            return f"{part_slot}/{parts[part_slot]}"
        return TWEAKS

    def label_for_point(self, x: float, y: float, category: str | None = None, part_slot: str | None = None) -> str:
        """A new node's file: --part, else the slot whose zone holds the point, else by item category, else tweaks."""
        if part_slot or not self.is_recipe:
            return self.default_label(part_slot)
        parts = self.recipe["parts"]
        for s in load_slots(self.root):
            if s.zone and s.name in parts and s.polygon().contains(ShpPoint(x, y)):
                if s.structural and category:  # items go to the fit-out slot of the same zone
                    continue
                return f"{s.name}/{parts[s.name]}"
        slot = CATEGORY_SLOT.get(category or "")
        if slot in parts:
            return f"{slot}/{parts[slot]}"
        if not category and "layout" in parts:
            return f"layout/{parts['layout']}"
        return TWEAKS

    def find(self, kind: str, node_id: str) -> tuple[str, dict, str] | None:
        """(label, entry, collection) of the entry that adds or modifies `node_id`, or None."""
        add, mod, _ = KINDS[kind]
        labels = list(self.parts) + ([TWEAKS] if self.is_recipe else [self.recipe["name"]])
        for coll in (add, mod):
            if coll is None:
                continue
            for label in labels:
                doc = self.recipe.get("tweaks") or {} if label == TWEAKS else self.doc(label)
                for e in doc.get(coll, []):
                    if e["id"] == node_id:
                        return label, e, coll
        return None

    def using(self) -> dict[str, list[str]]:
        """Changed part -> variants that use it (other than this one)."""
        out = {}
        for label in self.dirty:
            if label in self.parts:
                slot, part = label.split("/")
                out[label] = [v for v in recipes_using(slot, part, self.root) if v != self.variant]
        return out

    def save(self) -> list[Path]:
        written = []
        for label in sorted(self.dirty):
            p = self.path_of(label)
            data = self.recipe if p == self.recipe_path else self.parts[label]
            if p == self.recipe_path and "tweaks" in data and not any(data["tweaks"].values()):
                del data["tweaks"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(dump_json(data))
            written.append(p)
        return written
