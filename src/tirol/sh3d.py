"""Export a plan (base or design variant) to a Sweet Home 3D file (.sh3d) for hand editing.

Sweet Home 3D (free, open source) reads a zip whose ``Home.xml`` entry describes the home; the models it
references are single-file entries at the root of the same zip, listed with their SHA-1 in ``ContentDigests``. This writes one such file per plan:

- walls: one SH3D wall per path segment, on the wall *centreline* (face path shifted half the thickness to the
  ``grow`` side), segments of one wall joined so the corners mitre;
- openings (doors, windows, passages): ``doorOrWindow`` frames that cut their wall (windows: + sill and mullion);
- rooms: floor polygons with their names;
- items (furniture, kitchen runs, sanitary): boxes with the item's footprint, height and elevation; kitchen-run
  features (oven, sink, ...) as text labels at their position;
- fixtures (stair): a stepped block.

Every object is named ``<plan id> · <name>`` and carries a ``tirol_id`` property, so an edited file can be read
back by id (the planned import step). Units: SH3D uses cm with the y axis pointing down on screen, so plan mm map
to ``(x / 10, -y / 10)``: the street is at the bottom, the garden at the top, as in our plan PNGs, not mirrored.
Item angles flip sign for the same reason. Geometry here is a working copy for editing ideas, not a source of
truth: ``model/plan.json`` and ``model/variants/*.json`` stay authoritative.
"""

from __future__ import annotations

import base64
import hashlib
import itertools
import math
import struct
import zipfile
import zlib
from pathlib import Path
from xml.sax.saxutils import quoteattr

from tirol.export import opening_boxes
from tirol.paths import outputs
from tirol.plan import Plan

ZIP_DATE = (2026, 1, 1, 0, 0, 0)  # fixed timestamps: identical input -> identical file
SH3D_VERSION = "7000"

# item category -> ARGB colour (Sweet Home 3D overrides the model's material with it)
CATEGORY_COLORS = {
    "kitchen": "FFE8E2D6",
    "dining": "FFB08A5A",
    "living": "FFA9B8A0",
    "storage": "FFD9CDB8",
    "sanitary": "FFF4F4F4",
    "bedroom": "FFB9C4D6",
    "work": "FFC9B79C",
    "play": "FFE2B86A",
    "deco": "FF8FA88A",
}
DEFAULT_COLOR = "FFCCCCCC"
STAIR_COLOR = "FFB89B72"
FRAME_COLOR = "FFF2F0EA"


# ---------------------------------------------------------------- coordinates


def cm(v: float) -> float:
    return round(v / 10.0, 2)


def to_sh3d(x: float, y: float) -> tuple[float, float]:
    """Plan mm (y towards the garden) -> SH3D cm (y down on screen)."""
    return cm(x), cm(-y)


def angle_to_sh3d(plan_angle_rad: float) -> float:
    """Counter-clockwise plan angle -> SH3D angle (clockwise on screen), in [0, 2π)."""
    return round((-plan_angle_rad) % (2 * math.pi), 6)


def centreline(path: list[list[float]], thickness: float, grow: str) -> list[tuple[float, float]]:
    """Wall face path shifted half the thickness to the grow side, with mitred corners."""
    d = thickness / 2 * (1 if grow == "left" else -1)
    pts = [tuple(map(float, p)) for p in path]
    normals = []  # left normal of each segment
    for (x1, y1), (x2, y2) in itertools.pairwise(pts):
        length = math.hypot(x2 - x1, y2 - y1)
        normals.append((-(y2 - y1) / length, (x2 - x1) / length))
    out = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            nx, ny = normals[0]
        elif i == len(pts) - 1:
            nx, ny = normals[-1]
        else:  # mitre: bisector of the two normals, scaled so both faces stay at distance d
            (ax, ay), (bx, by) = normals[i - 1], normals[i]
            mx, my = ax + bx, ay + by
            denom = 1 + ax * bx + ay * by
            if denom < 1e-6:  # 180° turn: no sensible mitre
                nx, ny = ax, ay
            else:
                nx, ny = mx / denom, my / denom
        out.append((x + nx * d, y + ny * d))
    return out


# ---------------------------------------------------------------- models (OBJ in the zip)


Box = tuple[float, float, float, float, float, float]


def _obj(boxes: list[Box]) -> str:
    """OBJ text for axis-aligned boxes (x0, y0, z0, x1, y1, z1) in model space (y up, front = +z). No materials:
    the piece's ``color`` applies."""
    lines = []
    for n, (x0, y0, z0, x1, y1, z1) in enumerate(boxes):
        for x, y, z in [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]:  # fmt: skip
            lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
        faces = [(1, 4, 3, 2), (5, 6, 7, 8), (1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
        lines += ["f " + " ".join(str(8 * n + i) for i in f) for f in faces]
    return "\n".join(lines) + "\n"


def _models() -> dict[str, str]:
    """Zip entry -> text for every model the export references."""
    stair_n = 13  # steps rise towards the back of the model (-z): the stair's top end
    steps = [(0, 0, 1 - (i + 1) / stair_n, 1, (i + 1) / stair_n, 1 - i / stair_n) for i in range(stair_n)]
    j = 0.06  # frame member size, as a fraction of the opening's width / height
    # jambs + head, 40 % of the wall depth; tiny corner markers stretch the bounding box to the full depth so
    # the frame sits centred in the wall
    frame = [(0, 0, 0.3, j, 1, 0.7), (1 - j, 0, 0.3, 1, 1, 0.7), (0, 1 - j, 0.3, 1, 1, 0.7),
             (0, 0, 0, 0.001, 0.001, 0.001), (0.999, 0.999, 0.999, 1, 1, 1)]  # fmt: skip
    # windows: sill + centre mullion instead of glass; a thin transparent pane z-fights (stripes) in the
    # aerial view at house scale
    window = [*frame, (0, 0, 0.3, 1, j, 0.7), (0.5 - j / 4, 0, 0.45, 0.5 + j / 4, 1, 0.55)]
    return {
        "box.obj": _obj([(0, 0, 0, 1, 1, 1)]),
        "stair.obj": _obj(steps),
        "door.obj": _obj(frame),
        "window.obj": _obj(window),
    }


def _png_icon(rgb: tuple[int, int, int] = (190, 190, 190), size: int = 16) -> bytes:
    """A plain square PNG (furniture-list icon)."""
    raw = b"".join(b"\x00" + bytes(rgb) * size for _ in range(size))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


# ---------------------------------------------------------------- XML


def _attrs(**kw) -> str:
    return " ".join(f"{k}={quoteattr(str(v))}" for k, v in kw.items() if v is not None)


def _prop(tirol_id: str) -> str:
    return f"    <property {_attrs(name='tirol_id', value=tirol_id)}/>\n"


def _color(hex_rgb: str | None, fallback: str) -> str:
    return "FF" + hex_rgb[1:].upper() if hex_rgb else fallback


def walls_xml(plan: Plan) -> list[str]:
    out = []
    for w in plan.walls:
        pts = centreline(w["path"], w["thickness"], w["grow"])
        n = len(pts) - 1
        for i in range(n):
            (x1, y1), (x2, y2) = to_sh3d(*pts[i]), to_sh3d(*pts[i + 1])
            sid = f"{w['id']}#{i}" if n > 1 else w["id"]
            attrs = _attrs(
                id=sid,
                wallAtStart=f"{w['id']}#{i - 1}" if i > 0 else None,
                wallAtEnd=f"{w['id']}#{i + 1}" if i < n - 1 else None,
                xStart=x1, yStart=y1, xEnd=x2, yEnd=y2,
                height=cm(w["height"]), thickness=cm(w["thickness"]),
                pattern="hatchUp",
            )  # fmt: skip
            out.append(f"  <wall {attrs}>\n{_prop(w['id'])}  </wall>\n")
    return out


def openings_xml(plan: Plan) -> list[str]:
    out = []
    names = {o["id"]: o for o in plan.openings}
    for b in opening_boxes(plan):
        o = names[b["id"]]
        wall = plan.wall(o["wall"])
        x, y = to_sh3d(*b["center"])
        model = "window.obj" if b["kind"] == "window" else "door.obj"
        attrs = _attrs(
            id=b["id"],
            name=f"{b['id']} · {b['kind'].replace('_', ' ')}",
            model=model, icon="icon.png",
            x=x, y=y, elevation=cm(b["z0"]), angle=angle_to_sh3d(b["angle_rad"]),
            width=cm(b["length"]), depth=cm(wall["thickness"]), height=cm(b["z1"] - b["z0"]),
            doorOrWindow="true", wallThickness="1", wallDistance="0", wallCutOutOnBothSides="true",
            boundToWall="false", movable="false", color=FRAME_COLOR,
        )  # fmt: skip
        out.append(f"  <doorOrWindow {attrs}>\n{_prop(b['id'])}  </doorOrWindow>\n")
    return out


def rooms_xml(plan: Plan) -> list[str]:
    out = []
    for r in plan.rooms:
        attrs = _attrs(id=r["id"], name=r.get("name_en", r["id"]), areaVisible="true", floorVisible="true",
                       ceilingVisible="true")  # fmt: skip
        pts = "".join(f"    <point {_attrs(x=px, y=py)}/>\n" for px, py in (to_sh3d(*p) for p in r["polygon"]))
        out.append(f"  <room {attrs}>\n{_prop(r['id'])}{pts}  </room>\n")
    return out


def fixtures_xml(plan: Plan) -> list[str]:
    out = []
    for f in plan.fixtures:
        xs, ys = [p[0] for p in f["polygon"]], [p[1] for p in f["polygon"]]
        z0, z1 = f.get("z0", 0), f.get("z1", (plan.raw.get("levels") or {}).get("first_floor_finish", 2700))
        x, y = to_sh3d((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        stair = "stair" in f["kind"]
        attrs = _attrs(
            id=f["id"], name=f"{f['id']} · {f['kind']}",
            model="stair.obj" if stair else "box.obj", icon="icon.png",
            x=x, y=y, elevation=cm(z0), angle=0,
            width=cm(max(xs) - min(xs)), depth=cm(max(ys) - min(ys)), height=cm(z1 - z0),
            color=STAIR_COLOR, movable="false",
        )  # fmt: skip
        out.append(f"  <pieceOfFurniture {attrs}>\n{_prop(f['id'])}  </pieceOfFurniture>\n")
    return out


def items_xml(items) -> tuple[list[str], list[str]]:
    """(furniture, labels) for placed items; people (scale figures) are left out."""
    from tirol.design.library import is_person

    furniture, labels = [], []
    for it in items:
        if is_person(it.lib.key):
            continue
        x, y = to_sh3d(it.spec.x, it.spec.y)
        name = it.spec.label or it.lib.name
        attrs = _attrs(
            id=it.id, name=f"{it.id} · {name}", model="box.obj", icon="icon.png",
            x=x, y=y, elevation=cm(it.z0), angle=angle_to_sh3d(math.radians(it.spec.rotation)),
            width=cm(it.w), depth=cm(it.d), height=cm(it.h),
            color=_color(it.spec.color, CATEGORY_COLORS.get(it.lib.category, DEFAULT_COLOR)),
        )  # fmt: skip
        furniture.append(f"  <pieceOfFurniture {attrs}>\n{_prop(it.id)}  </pieceOfFurniture>\n")
        if it.spec.features:
            for role, (fx, fy) in it.feature_points().items():
                lx, ly = to_sh3d(fx, fy)
                labels.append(
                    f"  <label {_attrs(x=lx, y=ly)}>\n    <text>{role.replace('_', ' ')}</text>\n  </label>\n"
                )
    return furniture, labels


def home_xml(plan: Plan, items, name: str) -> str:
    furniture, labels = items_xml(items)
    body = (
        fixtures_xml(plan) + furniture + openings_xml(plan) + walls_xml(plan) + rooms_xml(plan) + labels
    )  # fmt: skip
    head = f"<?xml version='1.0'?>\n<home {_attrs(version=SH3D_VERSION, name=f'{name}.sh3d', wallHeight=270)}>\n"
    return head + "".join(body) + "</home>\n"


def content_digests(contents: dict[str, bytes]) -> bytes:
    """The ``ContentDigests`` entry: SHA-1 of every content entry. Without it Sweet Home 3D cannot tell the
    contents apart (it de-duplicates them by digest) and every piece gets the first model."""
    lines = ["ContentDigests-Version: 1", ""]
    for entry, data in contents.items():
        digest = base64.b64encode(hashlib.sha1(data).digest()).decode()
        lines += [f"Name: {entry}", f"SHA-1-Digest: {digest}", ""]
    return "\n".join(lines).encode()


def write_sh3d(plan: Plan, items, name: str, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    contents = {"icon.png": _png_icon()} | {k: v.encode() for k, v in _models().items()}
    xml = home_xml(plan, items, name).encode()
    entries = {"Home.xml": xml, **contents, "ContentDigests": content_digests(contents)}
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for entry, data in entries.items():
            info = zipfile.ZipInfo(entry, date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return out


def sh3d_path(name: str | None = None) -> Path:
    o = outputs(name)
    return o.model_dir / f"{o.name}.sh3d"


def export_base_sh3d(plan: Plan | None = None) -> Path:
    from tirol.design.apply import base_items

    plan = plan or Plan.load()
    return write_sh3d(plan, base_items(plan), "current", sh3d_path())


def export_variant_sh3d(name: str) -> Path:
    from tirol.design.apply import apply_variant, load_variant

    av = apply_variant(load_variant(name))
    return write_sh3d(av.plan, av.items, av.name, sh3d_path(av.name))


def main(args: list[str]) -> None:
    """`tirol sh3d [<variant> ...] [--all]`: no names = the base plan; --all = base plan + every variant."""
    from tirol.design.apply import list_variants
    from tirol.plan import ROOT

    names = [a for a in args if not a.startswith("-")]
    if "--all" in args:
        names = ["current", *list_variants()]
    paths = [export_base_sh3d() if n in ("current", None) else export_variant_sh3d(n) for n in names or ["current"]]
    for p in paths:
        print(f"sh3d: {p.relative_to(ROOT)}")
