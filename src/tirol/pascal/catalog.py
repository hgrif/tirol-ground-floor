"""Pascal CDN catalog, own-model GLB registries, and library-item classification tables."""

from __future__ import annotations

import sys
from pathlib import Path

from tirol.design.library import LIBRARY, is_person

CATALOG_CDN = "https://byrpxoiotywskoojsrzd.supabase.co/storage/v1/object/public/items/system/"
# Pascal catalogue (packages/editor/src/components/ui/item-catalog/catalog-items.tsx @ core PASCAL_CORE_VERSION):
# id -> (name, category, dimensions [w, h, d] m, offset, surface height or None)
CATALOG = {
    "sofa": ("Sofa", "furniture", [2.06, 0.74, 1.01], [-0.0023, 0.009, 0.0459], None),
    "livingroom-chair": ("Livingroom Chair", "furniture", [1.1, 0.75, 1.07], [0, 0.0001, 0.0053], None),
    "coffee-table": ("Coffee Table", "furniture", [1.72, 0.3, 1.04], [0, 0, 0.0089], 0.3),
    "dining-table": ("Dining Table", "furniture", [2.16, 0.7, 0.95], [0, 0, -0.0077], 0.7),
    "dining-chair": ("Dining Chair", "furniture", [0.47, 0.87, 0.5], [0, 0, 0.0016], None),
    "stool": ("Stool", "furniture", [0.52, 1.16, 0.55], [0, 0, 0], None),
    "tv-stand": ("TV Stand", "furniture", [1.86, 0.35, 0.32], [0, 0.2066, 0], 0.35),
    "bookshelf": ("Bookshelf", "furniture", [0.93, 1.99, 0.33], [0, 0, 0.0032], None),
    "closet": ("Closet", "furniture", [1.95, 2.26, 0.6], [0, 0, -0.0141], None),
    "dresser": ("Dresser", "furniture", [1.23, 0.73, 0.61], [0, 0, -0.0066], 0.73),
    "double-bed": ("Double Bed", "furniture", [1.52, 0.71, 2], [0.0042, 0, -0.0277], None),
    "office-table": ("Office Table", "furniture", [1.51, 0.76, 0.62], [-0.0001, 0, -0.0052], 0.75),
    "office-chair": ("Office Chair", "furniture", [0.66, 1.16, 0.69], [0.0024, 0.0015, 0.0332], None),
    "floor-lamp": ("Floor Lamp", "furniture", [0.7, 1.86, 0.69], [0.0341, 0.0045, 0.0219], None),
    "indoor-plant": ("Indoor Plant", "furniture", [0.69, 1.63, 0.83], [-0.0506, 0, 0.0664], None),
    "rectangular-carpet": ("Rectangular Carpet", "furniture", [2.78, 0.04, 1.81], [0, 0, 0], 0.03),
    "round-carpet": ("Round Carpet", "furniture", [1.99, 0.05, 1.99], [0, 0, 0], 0.04),
    "television": ("Television", "appliance", [1.62, 1.07, 0.38], [0, 0, 0], None),
    "toilet": ("Toilet", "bathroom", [0.42, 0.82, 0.72], [0, 0, -0.2393], None),
    "bathroom-sink": ("Bathroom Sink", "bathroom", [1.83, 0.97, 0.63], [0.1037, 0, 0.0221], None),
    "shower-square": ("Squared Shower", "bathroom", [0.81, 1.8, 0.81], [0.4, 0, -0.3995], None),
    "bathtub": ("Bathtub", "bathroom", [2.34, 0.79, 1.11], [0, 0, 0], None),
    "washing-machine": ("Washing Machine", "bathroom", [0.6, 0.86, 0.53], [0, 0, -0.0114], None),
    "fridge": ("Fridge", "kitchen", [0.7, 1.92, 0.72], [0, 0, -0.0507], None),
    "ceiling-lamp": ("Ceiling Lamp", "furniture", [0.55, 0.86, 0.55], [0, 0.8545, 0], None),
    "picture": ("Picture", "furniture", [1.47, 0.82, 0.06], [0, 0.41, 0], None),
}
# extra asset fields of hosted catalogue items, as in the catalogue: where they attach (`ceiling`: child of a ceiling,
# top flush with it; `wall-side`: child of a wall, on one of its faces) and the ceiling lamp's light
_LAMP_LIGHT = {
    "controls": [
        {
            "kind": "toggle",
        },
        {
            "kind": "slider",
            "label": "Intensity",
            "min": 0,
            "max": 100,
            "step": 1,
            "unit": "%",
            "displayMode": "dial",
            "default": 100,
        },
    ],
    "effects": [{"kind": "light", "color": "#ffffff", "intensityRange": [0, 2], "offset": [0, -0.3, 0]}],
}
CATALOG_EXTRA = {
    "ceiling-lamp": {"attachTo": "ceiling", "interactive": _LAMP_LIGHT},
    "picture": {"attachTo": "wall-side"},
}

# our library key -> Pascal catalogue id (also acts as fallback when an OWN_GLBS / WALL_GLBS file is absent)
# fmt: off
ITEM_MAP = {
    "sofa_2": "sofa", "sofa_3": "sofa", "sofa_1_5": "sofa", "sofa_chaise_end": "sofa", "sofa_corner": "sofa",
    "sofa_l": "sofa", "sofa_chaise_l": "sofa", "sofa_fat_joe": "sofa",  # L: two sofas (add_l_sofa) unless OWN_GLBS
    "sofa_l_rose_velvet": "sofa",  # owner photo L (own GLB; add_l_sofa as the fallback)
    "sofa_fat_joe_right": "sofa",
    "sofa_fat_joe_u": "sofa",  # own GLB primary; single catalogue sofa bbox as fallback (add_l_sofa cannot draw a U)
    "armchair": "livingroom-chair", "armchair_luca": "livingroom-chair", "armchair_evani": "livingroom-chair",
    "armchair_plump": "livingroom-chair", "armchair_mani": "livingroom-chair",
    "ottoman": "stool", "bar_stool": "stool",
    "coffee_table": "coffee-table", "side_table": "coffee-table", "side_table_pilastro": "coffee-table",
    "dining_table_4": "dining-table", "dining_table_6": "dining-table", "dining_table_8": "dining-table",
    "dining_table_oval": "dining-table", "dining_table_organic": "dining-table",
    "dining_table_round": "dining-table", "dining_table_round_d140": "dining-table",
    "dining_chair": "dining-chair",
    "tv_unit": "tv-stand", "tv_wall": "television",  # wall-hung own model (WALL_GLBS); catalogue TV only as fallback
    "pendant_light": "ceiling-lamp", "wall_art": "picture", "wall_light": "picture",  # hosted: ceiling / wall-side
    "bookcase": "bookshelf", "shelving": "bookshelf", "wardrobe": "closet", "sideboard": "dresser",
    "rug": "rectangular-carpet", "rug_round": "round-carpet", "rug_shag_pink": "rectangular-carpet",
    "floor_lamp": "floor-lamp", "plant": "indoor-plant", "plant_floor": "indoor-plant",
    "plant_hanging": "indoor-plant",  # shrunk and lifted by add_hanging_plant
    "desk": "office-table", "desk_160x80": "office-table", "desk_chair": "office-chair",
    "kids_chair": "dining-chair",  # scaled down to the 350 x 350 x 550 footprint
    "bed_double": "double-bed",
    "toilet_wall_hung": "toilet", "toilet_bowl_wall_hung": "toilet", "toilet_floor": "toilet",
    "washbasin": "bathroom-sink", "washbasin_double": "bathroom-sink", "hand_basin": "bathroom-sink",
    "shower": "shower-square", "bathtub": "bathtub",
    "washing_machine": "washing-machine", "dryer": "washing-machine", "washer_dryer_stack": "washing-machine",
    "fridge_american": "fridge",
}
# fmt: on

# built-in storage / technical boxes without a catalogue match -> one-module cabinet run of the given tier
BOX_CABINETS = {
    "bench_cabinet": "base",
    "bench": "base",
    "coat_cabinet": "tall",
    "hp_indoor_unit": "tall",
    "stove": "base",
    "tall_wall_cabinet": "wall",
    "ufh_manifold": "wall",
    "wc_wall_cabinet": "wall",
}

HANGING_POT_DROP = 350  # mm below the item's top: pot bottom of a hanging plant (bracket ~ item top)
HANGING_PLANT_H = 600  # mm: catalogue plant scaled to this height

# left out, with the reason (listed in the scene's site metadata and in docs/tools/pascal_editor.md)
SKIPPED = {
    "slat_screen": "slatted screen on a counter: no Pascal equivalent",
    "styling": "loose styling piece: Blender renders only",
    "bike_parking": "parking place, not an object",
    "curtain": "decor curtain panel: Blender renders only (no Pascal curtain model)",
    "wall_tiles": "8 mm tiled wall finish layer: Blender renders only (no Pascal tile overlay)",
}

# library key -> our own model, built with `uv run python scripts/build_item_glbs.py` (Blender, from the styled
# builders in scripts/blender/furniture.py) at the library's default w x d x h, origin = footprint centre on the floor,
# glTF +y up, front +z. Used instead of the catalogue model when the file exists.
OWN_GLBS = {
    "sofa_fat_joe": {"path": "assets/furniture/sofa_fat_joe.glb", "name": "Sofa Fat Joe (Loods 5)"},
    "sofa_fat_joe_right": {"path": "assets/furniture/sofa_fat_joe_right.glb", "name": "Sofa Fat Joe, chaise right"},
    "sofa_fat_joe_u": {"path": "assets/furniture/sofa_fat_joe_u.glb", "name": "U-sofa Fat Joe, two chaises"},
    "sofa_l_rose_velvet": {"path": "assets/furniture/sofa_l_rose_velvet.glb", "name": "L sofa, dusty-rose velvet"},
    "armchair_luca": {"path": "assets/furniture/armchair_luca.glb", "name": "Lounge chair Luca (Bronx71)"},
    "armchair_evani": {"path": "assets/furniture/armchair_evani.glb", "name": "Lounge chair Evani (Sklum)"},
    "armchair_plump": {
        "path": "assets/furniture/armchair_plump.glb",
        "name": "Lounge chair Plump, bronze (Nous Living)",
    },
    "dining_chair": {"path": "assets/furniture/dining_chair_cubu.glb", "name": "Dining chair Cubu (Mondo Collection)"},
    "dining_table_organic": {"path": "assets/furniture/dining_table_organic.glb", "name": "Organic dining table"},
    "armchair_mani": {"path": "assets/furniture/armchair_mani.glb", "name": "Armchair Mani (Jotex)"},
    "rug_shag_pink": {"path": "assets/furniture/rug_shag_pink.glb", "name": "Pink shag rug"},
}

# library key -> our own wall-hung model (stdlib box GLB from tirol.glb, `uv run python -m tirol.glb`): origin at the
# bottom centre of its back (= the wall face), front +z. Hung on the nearest wall face by add_wall_item.
WALL_GLBS = {
    "tv_wall": {
        "path": "assets/furniture/tv_wall.glb",
        "name": "TV, wall-mounted",
        "category": "appliance",
        "attachTo": "wall-side",
    },
}
WALL_REACH = 300  # mm: a wall item's back must be within this of a wall face, else it is skipped
WALL_SPAN_SLACK = 1000  # mm: penalty for a wall whose span the item's centre does not project onto (corners)

# catalogue model -> {surface (glTF material name): style material}; "*" = the item's own colour when it has one
ITEM_SLOTS = {
    "sofa": {"slot_body": "*sofa_fabric", "slot_cushion": "*sofa_fabric", "slot_pillow": "accent_primary"},
    "livingroom-chair": {
        "slot_body.009": "*sofa_fabric",
        "slot_cushion": "*sofa_fabric",
        "slot_pillow": "accent_secondary",
    },
    "rectangular-carpet": {"slot_b": "*rug", "slot_a": "rug:secondary"},
    "round-carpet": {"slot_b": "*rug", "slot_a": "rug:secondary"},
    "dining-chair": {"slot_seat": "*dining_chairs", "slot_headrest": "*dining_chairs", "slot_legs": "metal_hardware"},
    "stool": {"slot_seat": "*dining_wood", "slot_base": "metal_hardware"},
}

_DEFAULT_OWN_GLBS = OWN_GLBS
_DEFAULT_WALL_GLBS = WALL_GLBS


def active_own_glbs() -> dict:
    """Resolve OWN_GLBS honouring monkeypatches on either ``tirol.pascal`` or ``tirol.pascal.catalog``."""
    if OWN_GLBS is not _DEFAULT_OWN_GLBS:
        return OWN_GLBS
    pkg = sys.modules.get("tirol.pascal")
    if pkg is not None and hasattr(pkg, "OWN_GLBS"):
        return pkg.OWN_GLBS
    return OWN_GLBS


def active_wall_glbs() -> dict:
    """Resolve WALL_GLBS honouring monkeypatches on either ``tirol.pascal`` or ``tirol.pascal.catalog``."""
    if WALL_GLBS is not _DEFAULT_WALL_GLBS:
        return WALL_GLBS
    pkg = sys.modules.get("tirol.pascal")
    if pkg is not None and hasattr(pkg, "WALL_GLBS"):
        return pkg.WALL_GLBS
    return WALL_GLBS


def own_glb(key: str, root: Path | None = None) -> tuple[str, Path] | None:
    """(repo-relative path, absolute path) of our own model for a library key, or None (no entry / not built)."""
    from tirol.plan import ROOT

    entry = active_own_glbs().get(key)
    if not entry:
        return None
    path = (root or ROOT) / entry["path"]
    return (entry["path"], path) if path.is_file() else None


def own_wall_glb(key: str, root: Path | None = None) -> tuple[str, Path] | None:
    """(repo-relative path, absolute path) of our own wall-hung model for a library key, or None."""
    from tirol.plan import ROOT

    entry = active_wall_glbs().get(key)
    if not entry:
        return None
    path = (root or ROOT) / entry["path"]
    return (entry["path"], path) if path.is_file() else None


def hosted_attach(key: str) -> str | None:
    """How a library item is hosted in Pascal: ``wall-side`` (own wall model or a wall catalogue item), ``ceiling``,
    or None (stands on the floor)."""
    if own_wall_glb(key):
        return active_wall_glbs()[key]["attachTo"]
    return CATALOG_EXTRA.get(ITEM_MAP.get(key, ""), {}).get("attachTo")


def classify_library_key(key: str) -> str | None:
    """Return the explicit Pascal export classification for a ``LIBRARY`` key, or ``None`` if unclassified."""
    if is_person(key):
        return "person"
    if key in SKIPPED:
        return "skipped"
    lib = LIBRARY.get(key)
    if lib is not None and lib.kitchen_tier is not None:
        return "single_unit" if lib.role is not None else "kitchen_run"
    if key in BOX_CABINETS:
        return "box_cabinet"
    if key in WALL_GLBS:
        return "wall_glb"
    if key in OWN_GLBS:
        return "own_glb"
    if key in ITEM_MAP:
        return "item_map"
    return None
